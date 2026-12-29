<?php
declare(strict_types=1);

namespace CovidLens;

use PDO;
use RuntimeException;
use Throwable;

// Web entry point and shared routines for the offline queue CLI.
final class Rejection extends RuntimeException {}

function reject(int $code, string $reason): void
{
    throw new Rejection($reason, $code);
}

function store(): PDO
{
    umask(0077);
    $viaCli = PHP_SAPI === 'cli';
    $root = $viaCli ? __DIR__ : realpath($_SERVER['DOCUMENT_ROOT'] ?? '');
    if (!$root || $root === '/' || (!$viaCli && empty($_SERVER['DOCUMENT_ROOT']))) {
        throw new RuntimeException('Invalid document root.');
    }
    $dir = getenv('CVL_PAPERS_DIR') ?: ($viaCli ? '' : dirname($root) . '/covid19-papers');
    $dir = rtrim($dir, '/');
    if (strpos($dir, '/') !== 0 || is_link($dir) || realpath(dirname($dir)) === false) {
        throw new RuntimeException('Check CVL_PAPERS_DIR.');
    }
    $resolved = realpath($dir) ?: realpath(dirname($dir)) . '/' . basename($dir);
    foreach ([$root, __DIR__] as $location) {
        if (strpos($resolved . '/', $location . '/') === 0) {
            throw new RuntimeException('Storage must be outside the web root.');
        }
    }
    if (!is_dir($dir) && ($viaCli || !@mkdir($dir, 0700)) && !is_dir($dir)) {
        throw new RuntimeException('Create a private store before setup.');
    }
    $file = $dir . '/papers.sqlite';
    if ((fileperms($dir) & 0077) !== 0 || is_link($file)
        || (file_exists($file) && (fileperms($file) & 0077) !== 0)
       ) {
        throw new RuntimeException('Check the database path and permissions.');
    }

    $db = new PDO('sqlite:' . $file, null, null, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_TIMEOUT => 4,
    ]);
    $db->exec('PRAGMA secure_delete=ON');
    $db->exec("CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, identifier TEXT NOT NULL, reason TEXT NOT NULL,
        reports TEXT NOT NULL, targets TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
        notes TEXT DEFAULT '', result TEXT DEFAULT '', coverage TEXT DEFAULT '', lease TEXT DEFAULT '', until_at INTEGER DEFAULT 0,
        rev INTEGER DEFAULT 1, title_key TEXT NOT NULL, public INTEGER DEFAULT 0, conflict INTEGER DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state,created);
    CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS history (id TEXT, at TEXT, state TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS rates (actor TEXT NOT NULL, received INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS rate_time ON rates(received);
    CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, csrf TEXT, expires INTEGER);
    CREATE TABLE IF NOT EXISTS config (name TEXT PRIMARY KEY, value TEXT NOT NULL);");
    return $db;
}

function query(PDO $db, string $sql, array $params = []): \PDOStatement
{
    $q = $db->prepare($sql);
    $q->execute($params);
    return $q;
}

function atomic(PDO $db, callable $work)
{
    $db->exec('BEGIN IMMEDIATE');
    try {
        $result = $work();
        $db->exec('COMMIT');
        return $result;
    } catch (Throwable $e) {
        $db->exec('ROLLBACK');
        throw $e;
    }
}

function timeNow(): string
{
    return gmdate('Y-m-d\TH:i:s\Z');
}

function clean($text, string $label, int $min, int $max): string
{
    if (!is_string($text)) {
        reject(422, "Check the $label field.");
    }
    $text = trim(str_replace(["\r\n", "\r"], "\n", $text));
    $length = preg_match_all('/./us', $text);
    if ($length === false || $length < $min || $length > $max
        || !preg_match('/[\p{L}\p{N}]/u', $text)) {
        reject(422, "Use $min to $max characters for $label.");
    }
    if (preg_match('/[\x00-\x08\x0b-\x1f\x7f-\x9f\x{202a}-\x{202e}\x{2066}-\x{2069}]|<\s*[\/!a-z][^>]*>/iu', $text)) {
        reject(422, 'Use plain text without markup or hidden control characters.');
    }
    if (preg_match('/[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?:^|\s)\+\d[\d ()-]{8,}\d\b/i', $text)) {
        reject(422, 'Remove personal contact information.');
    }
    return $text;
}

function evidence($url): string
{
    if (!is_string($url)) {
        reject(422, 'Include a public HTTPS source.');
    }
    $url = trim($url);
    $parts = parse_url($url);
    $host = strtolower($parts['host'] ?? '');
    if (strlen($url) > 2048 || filter_var($url, FILTER_VALIDATE_URL) === false
        || strtolower($parts['scheme'] ?? '') !== 'https'
        || isset($parts['user']) || isset($parts['pass']) || ($parts['port'] ?? 443) !== 443
        || !filter_var($host, FILTER_VALIDATE_DOMAIN, FILTER_FLAG_HOSTNAME)
        || !preg_match('/\.[a-z]{2,63}\z/', $host)
        || preg_match('/\.(?:internal|local|localdomain|test|localhost|invalid|lan|home|arpa|onion|example)\z/', $host)
        || preg_match('/[\x00-\x20\\\\<>"\x7f]|%0[ad]|(?:[?&])(?:token|access_token|api_key|signature|password|secret|x-amz-signature)=/i', $url)) {
        reject(422, 'Use a public HTTPS link without credentials, access tokens or private addresses.');
    }
    return $url; // Never resolve or fetch submitted URLs.
}

function acceptRequest(): array
{
    $host = strtolower($_SERVER['HTTP_HOST'] ?? '');
    $origin = strtolower($_SERVER['HTTP_ORIGIN'] ?? '');
    $local = preg_match('/\A(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\z/', $host);
    if ($host === '' || ($origin !== "https://$host" && !($local && $origin === "http://$host"))
        || !in_array($_SERVER['HTTP_SEC_FETCH_SITE'] ?? 'same-origin', ['same-origin','none'], true)) {
        reject(403, 'Submit from the papers page on this site.');
    }
    if (strtolower(trim(explode(';', $_SERVER['CONTENT_TYPE'] ?? '')[0])) !== 'application/json') {
        reject(415, 'Send JSON.');
    }
    if ((int)($_SERVER['CONTENT_LENGTH'] ?? 0) > 32768) {
        reject(413, 'Submission is too large.');
    }
    $body = file_get_contents('php://input', false, null, 0, 32769);
    if ($body === false || strlen($body) > 32768) {
        reject(413, 'Submission is too large.');
    }
    $payload = json_decode($body, true, 4);
    if (!is_array($payload) || !$payload || array_key_exists(0, $payload)) {
        reject(400,'Send a JSON object.');
    }
    return $payload;
}


function setting(PDO $db, string $key): string {
    return (string)query($db,'SELECT value FROM config WHERE name=?',[$key])->fetchColumn();
}

function configure(PDO $db, string $key, string $val): void {
    query($db,'INSERT OR REPLACE INTO config(name,value) VALUES (?,?)',[$key,$val]);
}

function catalogue(): array {
    static $data;
    if (!$data) {
        $data = json_decode(file_get_contents(__DIR__.'/catalogue.json'),true);
        if (!isset($data['papers'],$data['reports'])) throw new RuntimeException('Missing source index');
    }
    return $data;
}

// Return the canonical key and a safe citation link. Never open a submitted URL.
function source($raw): array {
    if (!is_string($raw) || strlen($raw)>1024 || preg_match('/[\x00-\x1f\x7f]/',$raw))
        reject(422,'Enter one public link or study identifier.');
    $s=trim($raw);
    $url='';
    if (preg_match('~^https://~i',$s)) {
        $url=evidence($s);
        $parts=parse_url($url);
        $host=preg_replace('/^www\./','',strtolower($parts['host']));
        $path=$parts['path'] ?? '';
        $pathId=rawurldecode(ltrim($path,'/'));
        if (in_array($host,['doi.org','dx.doi.org'],true)) $s=$pathId;
        elseif ($host==='pubmed.ncbi.nlm.nih.gov' && preg_match('~^(\d{1,9})(?:/|$)~',$pathId,$m)) $s='PMID:'.$m[1];
        elseif ($host==='ncbi.nlm.nih.gov' && preg_match('~^pubmed/(\d{1,9})(?:/|$)~i',$pathId,$m)) $s='PMID:'.$m[1];
        elseif (in_array($host,['ncbi.nlm.nih.gov','pmc.ncbi.nlm.nih.gov'],true) && preg_match('~^(?:pmc/)?articles/(PMC\d+)(?:/|$)~i',$pathId,$m)) $s=$m[1];
        elseif ($host==='europepmc.org' && preg_match('~^articles?/(?:MED/(\d+)|(?:PMC/)?(PMC\d+))(?:/|$)~i',$pathId,$m)) $s=!empty($m[1])?'PMID:'.$m[1]:$m[2];
        elseif ($host==='clinicaltrials.gov' && preg_match('~^(?:study|ct2/show)/(NCT\d{8})(?:/|$)~i',$pathId,$m)) $s=$m[1];
        elseif (preg_match('~^doi/(?:full/|pdf/|abs/)?(10\.\d{4,9}/.+)$~i',$pathId,$m)) $s=$m[1];
        else {
            $params=[];
            foreach (explode('&',$parts['query'] ?? '') as $param) {
                if ($param!=='' && !preg_match('/^(utm_[^=]*|gclid|fbclid|mc_cid|mc_eid|ref_src)=/i',$param)) $params[]=$param;
            }
            sort($params,SORT_STRING);
            $tail=rtrim($path,'/').($params?'?'.implode('&',$params):'');
            if (!$tail) reject(422,'Link to the specific study instead of the website homepage.');
            return ['url:'.$host.$tail,'https://'.strtolower($parts['host']).$tail,''];
        }
    }
    if (preg_match('~^(?:doi:\s*)?(10\.\d{4,9}/[-a-z0-9._;()/:+]+)$~iD',$s,$m)) {
        $id=strtolower($m[1]); return [$id,'https://doi.org/'.$id,$id];
    }
    if (preg_match('/^(?:PMID\s*:?\s*([1-9]\d{0,8})|([1-9]\d{4,8}))$/iD',$s,$m)) {
        $id=$m[1]?:$m[2];return ['PMID:'.$id,'https://pubmed.ncbi.nlm.nih.gov/'.$id.'/','PMID:'.$id];
    }
    if (preg_match('/^(?:PMCID:\s*)?(PMC[1-9]\d{0,9})$/iD',$s,$m)) {
        $id=strtoupper($m[1]);return [$id,'https://pmc.ncbi.nlm.nih.gov/articles/'.$id.'/',$id];
    }
    if (preg_match('/^NCT\d{8}$/iD',$s)) {
        $id=strtoupper($s);return [$id,'https://clinicaltrials.gov/study/'.$id,$id];
    }
    reject(422,'Use a DOI, PubMed ID, PMC ID, NCT number or public HTTPS article link.');
}

function titleKey(string $title): string {
    $text=function_exists('mb_strtolower') ? mb_strtolower($title,'UTF-8') : strtolower($title);
    return preg_replace('/[^\p{L}\p{N}]+/u','',$text);
}

function existing(string $key, string $title=''): ?array {
    static $map;
    if ($map===null) {
        $map=[];
        foreach(catalogue()['papers'] as $p) {
            $ids=array_merge([$p['url'],$p['doi']??'',$p['pmcid']??''],$p['aliases']??[]);
            if (!empty($p['pmid'])) $ids[]='PMID:'.preg_replace('/^PMID:\s*/i','',$p['pmid']);
            if (stripos($p['url'],'clinicaltrials.gov/')!==false) $ids[]=$p['trial']??'';
            foreach(array_filter($ids) as $raw) {
                try { $map[source((string)$raw)[0]]=$p; } catch(Rejection $ignored) {}
            }
            $norm=titleKey($p['title']);
            if (strlen($norm)>=36) $map['title:'.$norm]=$p;
        }
    }
    return $map[$key]??($map['title:'.$title]??null);
}

function publicPaper(array $j): array {
    $id=$j['identifier'];
    return ['id'=>$j['id'],'url'=>$j['url'],'title'=>$j['title'],'kind'=>'Paper or study','year'=>'',
        'doi'=>strpos($id,'10.')===0?$id:'','pmid'=>strpos($id,'PMID:')===0?substr($id,5):'',
        'pmcid'=>strpos($id,'PMC')===0?$id:'','trial'=>strpos($id,'NCT')===0?$id:'',
        'reports'=>json_decode($j['reports'],true),'aliases'=>[],'stage'=>'Assessed'];
}

function duplicate(PDO $db,string $key,string $title='',string $except=''): ?array {
    $p=existing($key,$title);
    if ($p) return ['duplicate'=>true,'paper'=>$p];
    $row=query($db,'SELECT j.* FROM jobs j WHERE j.id<>? AND (j.id=(SELECT id FROM aliases WHERE alias=?) OR (j.title_key=? AND length(j.title_key)>=36 AND state<>"archived")) LIMIT 1',[$except,$key,$title])->fetch();
    return !$row ? null : ['duplicate'=>true,'paper'=>$row['public'] ? publicPaper($row) : null];
}

function actor(PDO $db): string {
    $secret=setting($db,'secret');
    if (!$secret) {
        query($db,'INSERT OR IGNORE INTO config VALUES (?,?)',['secret',bin2hex(random_bytes(32))]);
        $secret=setting($db,'secret');
    }
    return hash_hmac('sha256',$_SERVER['REMOTE_ADDR']??'unknown',$secret);
}

function limit(PDO $db,string $type,int $quarter,int $daily,int $total): void {
    $addr=$type.':'.actor($db);
    atomic($db,function() use($db,$type,$addr,$quarter,$daily,$total) {
        $t=time();
        query($db,'DELETE FROM rates WHERE received<?',[$t-86400]);
        $tally=query($db,'SELECT count(*) n,sum(received>=CAST(? AS INTEGER)) recent FROM rates WHERE actor=?',[$t-900,$addr])->fetch();
        if ($tally['n']>=$daily || $tally['recent']>=$quarter ||
            (int)query($db,'SELECT count(*) FROM rates WHERE actor LIKE ?',[$type.':%'])->fetchColumn()>=$total)
            reject(429,'Too many attempts. Please try again later.');
        query($db,'INSERT INTO rates VALUES (?,?)',[$addr,$t]);
    });
}

function ticket(PDO $db,string $purpose,string $stamp=''): string {
    if (!$stamp) $stamp=time().'.'.bin2hex(random_bytes(12));
    return $stamp.'.'.hash_hmac('sha256',$stamp.'|'.actor($db).'|'.$purpose,setting($db,'secret'));
}

function verify(PDO $db,$val,string $purpose,int $ttl,int $min=0): void {
    if (!is_string($val) || !preg_match('/^(\d{10})\.([a-f0-9]{24})\.[a-f0-9]{64}$/D',$val,$m)
        || !hash_equals(ticket($db,$purpose,$m[1].'.'.$m[2]),$val) || time()-(int)$m[1]>$ttl)
        reject(403,'Refresh the page and check the paper again.');
    if (time()-(int)$m[1]<$min) reject(429,'Please take a moment to check the citation and try again.');
}

function history(PDO $db,string $id,string $state,string $note=''): void {
    query($db,'INSERT INTO history VALUES (?,?,?,?)',[$id,timeNow(),$state,$note]);
}

function intake(PDO $db,array $p): array {
    $action=$p['action']??'';
    if (!in_array($action,['check','submit'],true) || ($p['website']??'')!=='' ||
        array_diff(array_keys($p),['source','nonce','action','title','website','reason','report','token','consent']))
        reject(400,'Check the form fields.');
    verify($db,$p['nonce']??null,'visit',7200,$action==='submit'?3:0);
    [$key,$url,$id]=source($p['source']??null);
    $binding='check|'.$p['nonce'].'|'.$key;
    if ($action==='check') {
        limit($db,'check',35,150,5000);
        return [200,duplicate($db,$key)??['duplicate'=>false,'paper'=>null,'token'=>ticket($db,$binding)]];
    }
    verify($db,$p['token']??null,$binding,1200);
    if (($p['consent']??null)!==true) reject(422,'Confirm the privacy statement.');
    $title=clean($p['title']??null,'title',5,300);
    $reason=($p['reason']??'')===''?'':clean($p['reason'],'reason',1,1500);
    if (preg_match('~https?://|www\.~i',$title.' '.$reason)) reject(422,'Use only the source field for links.');
    $report=$p['report']??'';
    if (!is_string($report) || ($report!=='' && !isset(catalogue()['reports'][$report]))) reject(422,'Select an existing report.');
    limit($db,'submit',4,12,300);
    return atomic($db,function() use($db,$key,$url,$id,$title,$reason,$report) {
        $norm=titleKey($title);
        $dup=duplicate($db,$key,$norm);
        if ($dup) return [409,$dup+['error'=>'This paper or title is already in the library or review queue.']];
        if ((int)$db->query("SELECT count(*) FROM jobs WHERE state='pending'")->fetchColumn()>=1000)
            reject(429,'The review queue is full. Please try again later.');
        $job=bin2hex(random_bytes(16));
        query($db,"INSERT INTO jobs(id,title,title_key,url,identifier,reason,reports,targets,state,created,updated)
            VALUES (?,?,?,?,?,?,?,?, 'pending',?,?)",[$job,$title,$norm,$url,$id,$reason,
            json_encode($report?[$report]:[]),'["reports","conclusions","dashboards"]',timeNow(),timeNow()]);
        query($db,'INSERT INTO aliases VALUES (?,?)',[$key,$job]);
        history($db,$job,'pending');
        return [201,['ok'=>true]];
    });
}


function sessionCookie(string $val, int $age): void {
    $host=$_SERVER['HTTP_HOST']??'';
    $local=preg_match('/^(localhost|127\.0\.0\.1)(:\d+)?$/D',$host);
    header('Set-Cookie: cvlp='.$val.'; Path=/covid19/; Max-Age='.$age.'; HttpOnly; SameSite=Strict'.($local?'':'; Secure'));
}

function selectList($items,array $allowed): array {
    if (!is_array($items) || count($items)>count($allowed)) reject(422,'Invalid selection.');
    foreach($items as $item) if (!in_array($item,$allowed,true)) reject(422,'Unknown selection.');
    return array_values(array_unique($items));
}

function admin(PDO $db,array $p): array {
    $a=$p['action'];
    if ($a==='login') {
        limit($db,'login',8,40,500);
        $hash=setting($db,'password');
        if (!$hash || !is_string($p['password']??null) || strlen($p['password'])>72 || !password_verify($p['password'],$hash))
            reject(401,'Sign-in failed.');
        $token=bin2hex(random_bytes(32));
        $csrf=bin2hex(random_bytes(32));
        query($db,'DELETE FROM sessions WHERE expires<?',[time()]);
        query($db,'INSERT INTO sessions VALUES (?,?,?)',[hash('sha256',$token),$csrf,time()+14400]);
        sessionCookie($token,14400);
        return [200,['csrf'=>$csrf]];
    }
    $digest=hash('sha256',$_COOKIE['cvlp']??'');
    $csrf=query($db,'SELECT csrf FROM sessions WHERE digest=? AND expires>?',[$digest,time()])->fetchColumn();
    if (!$csrf) reject(401,'Sign in to manage studies.');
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
        return [200,['items'=>$items,'reports'=>catalogue()['reports'],'csrf'=>$csrf,'heartbeat'=>setting($db,'heartbeat')]];
    }
    if (!is_string($p['csrf']??null) || !hash_equals($csrf,$p['csrf'])) reject(403,'Refresh your session.');
    if ($a==='logout') {
        query($db,'DELETE FROM sessions WHERE digest=?',[$digest]);
        sessionCookie('',0);
        return [200,['ok'=>true]];
    }
    if ($a==='rotate') {
        $new=$p['password']??null;
        $old=$p['current']??null;
        if (!is_string($new)||strlen($new)<16||strlen($new)>72||!is_string($old)||
            !password_verify($old,setting($db,'password'))) reject(422,'Check the current password and use 16 to 72 bytes for the new one.');
        $hash=password_hash($new,PASSWORD_DEFAULT);
        if (!$hash) throw new RuntimeException();
        atomic($db,function()use($db,$hash){configure($db,'password',$hash);$db->exec('DELETE FROM sessions');});
        sessionCookie('',0);
        return [200,['ok'=>true]];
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

function serve(): array {
    $db=store();
    if ($_SERVER['REQUEST_METHOD']==='GET') {
        $out=catalogue();
        foreach($db->query('SELECT * FROM jobs WHERE public=1 AND state="assessed" ORDER BY updated DESC') as $job) {
            try {
                if (!existing(source($job['url'])[0],$job['title_key'])) $out['papers'][]=publicPaper($job);
            } catch(Rejection $ignored) {}
        }
        return [200,$out+['nonce'=>ticket($db,'visit')]];
    }
    if ($_SERVER['REQUEST_METHOD']!=='POST' || $_GET) reject(405,'Unsupported request.');
    $p=acceptRequest();
    if (!is_string($p['action']??null)) reject(400,'Choose an action.');
    if (in_array($p['action'],['check','submit'],true)) return intake($db,$p);
    return admin($db,$p);
}

if (PHP_SAPI!=='cli') {
    ini_set('display_errors','0');
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
    header('X-Robots-Tag: noindex');
    try { [$status,$payload]=serve(); }
    catch (Rejection $e) { $status=$e->getCode(); $payload=['error'=>$e->getMessage()]; }
    catch (Throwable $e) { $status=503; $payload=['error'=>'The library service is temporarily unavailable.']; }
    http_response_code($status);
    echo json_encode($payload,JSON_INVALID_UTF8_SUBSTITUTE|JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);
}
