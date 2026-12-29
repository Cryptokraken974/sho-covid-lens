<?php
declare(strict_types=1);
namespace CovidLens;

if (PHP_SAPI!=='cli') {http_response_code(404); exit;}
require getenv('CVL_API') ?: __DIR__.'/papers.php';
$db=store();
$cmd=$argv[1]??'';
if ($cmd==='init'||$cmd==='reset') {
    $secret=trim(stream_get_contents(STDIN,128));
    if (strlen($secret)<20||strlen($secret)>72) throw new \RuntimeException('Provide 20 to 72 bytes on stdin.');
    $hash=password_hash($secret,PASSWORD_DEFAULT);
    if (!$hash) throw new \RuntimeException();
    atomic($db,function()use($db,$hash,$cmd) {
        if (setting($db,'password')!=='' && $cmd==='init') throw new \RuntimeException('Already configured.');
        configure($db,'password',$hash);
        $db->exec('DELETE FROM sessions');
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
throw new \RuntimeException('Use init, reset, claim or finish.');
