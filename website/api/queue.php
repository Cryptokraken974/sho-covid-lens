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

function manage(PDO $db,array $p): array {
    $a=$p['action'];
    if ($a==='list') {
        $items=$db->query('SELECT id,title,url,identifier,reason,reports,targets,state,created,updated,notes,result,coverage,rev,public,conflict FROM jobs ORDER BY updated DESC,rowid DESC')->fetchAll();
        $logs=[];
        foreach($db->query('SELECT * FROM history ORDER BY rowid DESC') as $h) $logs[$h['id']][]=$h;
        foreach($items as &$row) {
            $row['reports']=json_decode($row['reports'],true);
            $row['targets']=json_decode($row['targets'],true);
            $row['history']=$logs[$row['id']]??[];
            $row['rev']=(int)$row['rev'];
            $row['public']=(bool)$row['public'];
            $row['conflict']=(bool)$row['conflict'];
        }
        return [200,['items'=>$items,'reports'=>catalogue()['reports'],'heartbeat'=>setting($db,'heartbeat')]];
    }
    $id=$p['id']??'';
    if (!is_string($id) || !preg_match('/^[a-f0-9]{32}$/D',$id)) reject(422,'Select a paper.');
    return atomic($db,function() use($db,$p,$id,$a) {
        $job=query($db,'SELECT * FROM jobs WHERE id=?',[$id])->fetch();
        if (!$job) reject(404,'Study unavailable.');
        if ((int)$job['rev']!==($p['rev']??null)) reject(409,'This record changed. Refresh before deciding.');
        $state=$job['state'];
        $allowed=[
            'save'=>['pending','review','failed','assessed'],
            'queue'=>['pending','review','failed','assessed'],
            'assess'=>['review','failed','assessed'],
            'archive'=>['pending','queued','review','failed','assessed','running'],
            'restore'=>['archived'],
            'cancel'=>['queued','running']
        ];
        if (!isset($allowed[$a]) || !in_array($state,$allowed[$a],true)) reject(409,'Action unavailable for this stage.');
        $reports=selectList($p['reports']??[],array_keys(catalogue()['reports']));
        $targets=selectList($p['targets']??[],['reports','dashboards','conclusions']);
        $notes=($p['notes']??'')===''?'':clean($p['notes'],'private notes',1,3000);
        $title=clean($p['title']??$job['title'],'title',5,300);
        if (preg_match('~https?://|www\.~i',$title)) reject(422,'Keep links out of the title.');
        $norm=titleKey($title);
        [$key,$url,$identifier]=source($p['source']??$job['url']);
        $changed=$url!==$job['url'];
        if ($changed) {
            if (!in_array($a,['save','queue'],true)) reject(409,'Save the new citation first.');
            if (duplicate($db,$key,$norm,$id)) reject(409,'Already in the library or inbox.');
            query($db,'DELETE FROM aliases WHERE id=?',[$id]);
            query($db,'UPDATE jobs SET conflict=0 WHERE id=?',[$id]);
            query($db,'INSERT INTO aliases VALUES (?,?)',[$key,$id]);
            $state='pending';
        }
        if ($a==='queue' && !$targets) reject(422,'Select at least one reassessment target.');
        if ($a==='assess' && (!$notes || ($p['confirm']??false)!==true))
            reject(422,'Record the assessment and confirm publication of the citation.');
        $next=['save'=>$state,'queue'=>'queued','archive'=>'archived','restore'=>'pending','assess'=>'assessed','cancel'=>'pending'][$a];
        if ($a==='save' && $state==='assessed' && ($title!==$job['title'] || $reports!==json_decode($job['reports'],true)))
            reject(409,'Use Publish citation to confirm changes to public information.');
        if ($a==='assess' && ($job['conflict'] || duplicate($db,$key,$norm,$id)))
            reject(409,'A matching paper already exists. Archive the duplicate.');
        $result=$changed||$a==='queue'?'':$job['result'];
        $coverage=$changed||$a==='queue'?'':$job['coverage'];
        query($db,"UPDATE jobs SET state=?,title=?,title_key=?,url=?,identifier=?,reports=?,targets=?,notes=?,result=?,coverage=?,
            public=?,lease='',until_at=0,rev=rev+1,updated=? WHERE id=?",[$next,$title,$norm,$url,$identifier,
            json_encode($reports),json_encode($targets),$notes,$result,$coverage,(int)($next==='assessed'),timeNow(),$id]);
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
if ($cmd==='claim') {
    $result=atomic($db,function()use($db){
        configure($db,'heartbeat',timeNow());
        $item=query($db,"SELECT * FROM jobs WHERE state='queued' OR (state='running' AND until_at<?)
            ORDER BY updated,rowid LIMIT 1",[time()])->fetch();
        if (!$item) return null;
        $lease=bin2hex(random_bytes(24));
        query($db,"UPDATE jobs SET state='running',lease=?,until_at=?,updated=?,rev=rev+1 WHERE id=?",[$lease,time()+600,timeNow(),$item['id']]);
        history($db,$item['id'],'running');
        $job=array_intersect_key($item,array_flip(['id','title','identifier','url','reason']));
        $job['reports']=json_decode($item['reports'],true);
        $job['targets']=json_decode($item['targets'],true);
        return ['lease'=>$lease,'job'=>$job];
    });
    echo json_encode($result,JSON_THROW_ON_ERROR);
    exit;
}
if ($cmd==='finish') {
    $p=json_decode(stream_get_contents(STDIN,65536),true,8,JSON_THROW_ON_ERROR);
    $answer=atomic($db,function()use($db,$p){
        $item=query($db,"SELECT * FROM jobs WHERE id=? AND state='running' AND lease=? AND until_at>?",[$p['id'],$p['lease'],time()])->fetch();
        if (!$item) return ['ok'=>false];
        $r=$p['result'];
        $status=$r['status']??'failed';
        if (!in_array($status,['review','failed'],true)||!is_string($r['summary'])||strlen($r['summary'])>24000)
            throw new \RuntimeException('Invalid result.');
        $summary=$r['summary'];
        $matches=selectList($r['reports']??[],array_keys(catalogue()['reports']));
        if ($matches) $summary.="\n\nSuggested reports · ".implode(', ',$matches);
        $conflict=0;
        foreach (($r['identifiers']??[]) as $alt) {
            try { [$alias]=source($alt); } catch(Rejection $ignored) {continue;}
            if (duplicate($db,$alias,'',$item['id'])) {
                $conflict=1;
                $summary="Possible duplicate in the library or inbox. Compare identifiers before deciding.\n".$summary;
                continue;
            }
            query($db,'INSERT OR IGNORE INTO aliases VALUES (?,?)',[$alias,$item['id']]);
        }
        query($db,"UPDATE jobs SET state=?,coverage=?,result=?,conflict=?,lease='',until_at=0,updated=?,rev=rev+1 WHERE id=?",
             [$status,$r['coverage']??'',$summary,$conflict,timeNow(),$item['id']]);
        history($db,$item['id'],$status,$summary);
        configure($db,'heartbeat',timeNow());
        return ['ok'=>true];
    });
    echo json_encode($answer,JSON_THROW_ON_ERROR);
    exit;
}
throw new \RuntimeException('Unsupported queue command.');
