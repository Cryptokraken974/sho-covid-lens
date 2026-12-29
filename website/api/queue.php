<?php
declare(strict_types=1);
namespace CovidLens;
use PDO;

if (PHP_SAPI!=='cli') {http_response_code(404); exit;}
require getenv('CVL_API') ?: __DIR__.'/papers.php';
$db=store();
$cmd=$argv[1]??'';
function selectList($items,array $allowed): array {
    if (!is_array($items) || count($items)>count($allowed)) reject(422,'Invalid selection.');
    foreach($items as $item) if (!in_array($item,$allowed,true)) reject(422,'Unknown selection.');
    return array_values(array_unique($items));
}

// Old in-flight and unreviewed records return to manual review. Keep their history.
function reviewState(string $state): string {
    return in_array($state,['queued','running','review','failed'],true) ? 'pending' : $state;
}

function manage(PDO $db,array $p): array {
    $a=$p['action'];
    if (!in_array($a,['list','save','archive','restore','assess'],true))
        reject(400,'Unsupported action.');
    if (array_diff(array_keys($p),['action','id','rev','reports','notes','title','source','confirm']))
        reject(400,'Unsupported review field.');
    if ($a==='list') {
        $items=$db->query('SELECT id,title,url,identifier,reason,reports,state,created,updated,notes,result,coverage,rev,public,conflict FROM jobs ORDER BY updated DESC,rowid DESC')->fetchAll();
        $logs=[];
        foreach($db->query('SELECT * FROM history ORDER BY rowid DESC') as $h) $logs[$h['id']][]=$h;
        foreach($items as &$row) {
            $row['reports']=json_decode($row['reports'],true);
            $row['state']=reviewState($row['state']);
            $row['history']=$logs[$row['id']]??[];
            $row['rev']=(int)$row['rev'];
            $row['public']=(bool)$row['public'];
            $row['conflict']=(bool)$row['conflict'];
        }
        return [200,['items'=>$items,'reports'=>catalogue()['reports']]];
    }
    $id=$p['id']??'';
    if (!is_string($id) || !preg_match('/^[a-f0-9]{32}$/D',$id)) reject(422,'Select a paper.');
    return atomic($db,function() use($db,$p,$id,$a) {
        $job=query($db,'SELECT * FROM jobs WHERE id=?',[$id])->fetch();
        if (!$job) reject(404,'Study unavailable.');
        if ((int)$job['rev']!==($p['rev']??null)) reject(409,'This record changed. Refresh before deciding.');
        $state=reviewState($job['state']);
        $allowed=[
            'save'=>['pending','assessed'],
            'assess'=>['pending','assessed'],
            'archive'=>['pending','assessed'],
            'restore'=>['archived']
        ];
        if (!isset($allowed[$a]) || !in_array($state,$allowed[$a],true)) reject(409,'Action unavailable for this stage.');
        $reports=selectList($p['reports']??[],array_keys(catalogue()['reports']));
        $notes=($p['notes']??'')===''?'':clean($p['notes'],'private notes',1,3000);
        $title=clean($p['title']??$job['title'],'title',5,300);
        if (preg_match('~https?://|www\.~i',$title)) reject(422,'Keep links out of the title.');
        $norm=titleKey($title);
        [$key,$url,$identifier]=source($p['source']??$job['url']);
        $changed=$url!==$job['url'];
        if ($changed) {
            if ($a!=='save') reject(409,'Save the new citation first.');
            if (duplicate($db,$key,$norm,$id)) reject(409,'Already in the library or inbox.');
            query($db,'DELETE FROM aliases WHERE id=?',[$id]);
            query($db,'UPDATE jobs SET conflict=0 WHERE id=?',[$id]);
            query($db,'INSERT INTO aliases VALUES (?,?)',[$key,$id]);
            $state='pending';
        }
        if ($a==='assess' && (!$notes || ($p['confirm']??false)!==true))
            reject(422,'Record the assessment and confirm publication of the citation.');
        $next=['save'=>$state,'archive'=>'archived','restore'=>'pending','assess'=>'assessed'][$a];
        if ($a==='save' && $state==='assessed' && ($title!==$job['title'] || $reports!==json_decode($job['reports'],true)))
            reject(409,'Use Publish citation to confirm changes to public information.');
        if ($a==='assess' && ($job['conflict'] || duplicate($db,$key,$norm,$id)))
            reject(409,'A matching paper already exists. Archive the duplicate.');
        $result=$changed?'':$job['result'];
        $coverage=$changed?'':$job['coverage'];
        query($db,"UPDATE jobs SET state=?,title=?,title_key=?,url=?,identifier=?,reports=?,notes=?,result=?,coverage=?,
            public=?,lease='',until_at=0,rev=rev+1,updated=? WHERE id=?",[$next,$title,$norm,$url,$identifier,
            json_encode($reports),$notes,$result,$coverage,(int)($next==='assessed'),timeNow(),$id]);
        history($db,$id,$next,$notes);
        return [200,['ok'=>true]];
    });
}

// Private connection only. Web requests never enter the editor or worker commands.
if ($cmd==='manage') {
    try {
        $raw=stream_get_contents(STDIN,32769);
        if (strlen($raw)>32768) reject(413,'Request is too large.');
        $p=json_decode($raw,true,5);
        if (!is_array($p) || !is_string($p['action']??null)) reject(400,'Choose an action.');
        [$status,$payload]=manage($db,$p);
    } catch (Rejection $e) {
        $status=$e->getCode();
        $payload=['error'=>$e->getMessage()];
    }
    echo json_encode(['status'=>$status,'body'=>$payload],JSON_THROW_ON_ERROR);
    exit;
}
if ($cmd==='retire-password') {
    atomic($db,function()use($db) {
        $db->exec("DROP TABLE IF EXISTS sessions");
        $db->exec("DELETE FROM config WHERE name='password'");
    });
    echo '{"ok":true}';
    exit;
}
// A legacy scheduled client must never receive work or write late results.
if ($cmd==='claim') {
    echo 'null';
    exit;
}
if ($cmd==='finish') {
    echo '{"ok":false}';
    exit;
}
throw new \RuntimeException('Unsupported inbox command.');
