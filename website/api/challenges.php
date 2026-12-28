<?php
declare(strict_types=1);

namespace CovidLens;

use PDO;
use RuntimeException;
use Throwable;

// Web entry point and shared routines for the offline moderation CLI.
final class Rejection extends RuntimeException {}

function reject(int $code, string $reason): never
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
    $dir = getenv('CVL_REVIEW_DIR') ?: ($viaCli ? '' : dirname($root) . '/covid19-review');
    $dir = rtrim($dir, '/');
    if (!str_starts_with($dir, '/') || is_link($dir) || realpath(dirname($dir)) === false) {
        throw new RuntimeException('Check CVL_REVIEW_DIR.');
    }
    $resolved = realpath($dir) ?: realpath(dirname($dir)) . '/' . basename($dir);
    foreach ([$root, __DIR__] as $location) {
        if (str_starts_with($resolved . '/', $location . '/')) {
            throw new RuntimeException('Storage must be outside the web root.');
        }
    }
    if (!is_dir($dir) && ($viaCli || !@mkdir($dir, 0700)) && !is_dir($dir)) {
        throw new RuntimeException('Create a private store before moderation.');
    }
    $file = $dir . '/challenges.sqlite';
    if ((fileperms($dir) & 0077) !== 0 || is_link($file)
        || (file_exists($file) && (fileperms($file) & 0077) !== 0)
        || ($viaCli && !is_file($file))) {
        throw new RuntimeException('Check the database path and permissions.');
    }

    $db = new PDO('sqlite:' . $file, null, null, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_TIMEOUT => 4,
    ]);
    $db->exec('PRAGMA secure_delete=ON');
    $db->exec("CREATE TABLE IF NOT EXISTS challenges (
        id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, finding TEXT NOT NULL,
        type TEXT NOT NULL, evidence TEXT NOT NULL, argument TEXT NOT NULL,
        correction TEXT NOT NULL, submitted TEXT NOT NULL, updated TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', response TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS review_idx ON challenges(status, finding, updated);
    CREATE TABLE IF NOT EXISTS audit (
        id TEXT NOT NULL, revision INTEGER NOT NULL, updated TEXT NOT NULL,
        status TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(id,revision)
    );
    CREATE TABLE IF NOT EXISTS rates (actor TEXT NOT NULL, received INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS rate_time ON rates(received);
    CREATE TABLE IF NOT EXISTS config (name TEXT PRIMARY KEY, value TEXT NOT NULL);");
    return $db;
}

function query(PDO $db, string $sql, array $params = []): \PDOStatement
{
    $q = $db->prepare($sql);
    $q->execute($params);
    return $q;
}

function atomic(PDO $db, callable $work): mixed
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

function finding(mixed $value): string
{
    if (!is_string($value) || !preg_match('/\A[a-z0-9][a-z0-9_.-]{0,119}\z/i', $value)) {
        reject(422, 'Select a valid finding.');
    }
    $ids = json_decode(file_get_contents(__DIR__ . '/findings.json'), true, 4, JSON_THROW_ON_ERROR);
    if (!in_array($value, $ids, true)) {
        reject(404, 'Unknown finding.');
    }
    return $value;
}

function receipt(mixed $id): string
{
    if (!is_string($id) || !preg_match('/\A[a-f0-9]{32}\z/', $id)) {
        reject(404, 'Receipt not found.');
    }
    return $id;
}

function clean(mixed $text, string $label, int $min, int $max): string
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

function evidence(mixed $url): string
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

function values(array $payload): array
{
    $type = $payload['type'] ?? null;
    if (!in_array($type, ['source', 'data', 'method', 'interpretation', 'other'], true)) {
        reject(422, 'Choose a challenge type.');
    }
    return [
        'finding' => finding($payload['finding'] ?? null),
        'type' => $type,
        'evidence' => evidence($payload['evidence'] ?? null),
        'argument' => clean($payload['argument'] ?? null, 'argument', 20, 3000),
        'correction' => clean($payload['correction'] ?? null, 'correction', 10, 1500),
    ];
}

function acceptRequest(): array
{
    $host = strtolower($_SERVER['HTTP_HOST'] ?? '');
    $origin = strtolower($_SERVER['HTTP_ORIGIN'] ?? '');
    $local = preg_match('/\A(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\z/', $host);
    if ($host === '' || ($origin !== "https://$host" && !($local && $origin === "http://$host"))
        || !in_array($_SERVER['HTTP_SEC_FETCH_SITE'] ?? 'same-origin', ['same-origin','none'], true)) {
        reject(403, 'Submit from the review page on this site.');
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
    if (!is_array($payload) || array_is_list($payload)
        || array_diff(array_keys($payload), ['finding','type','evidence','argument','correction','website'])
        || ($payload['website'] ?? '') !== '') {
        reject(400, 'Check the submission format.');
    }
    return values($payload);
}

function submit(array $fields): array
{
    $db = store();
    return atomic($db, function () use ($db, $fields) {
        $digest = hash('sha256', json_encode($fields, JSON_THROW_ON_ERROR));
        $existing = query($db, 'SELECT id,status FROM challenges WHERE digest=?', [$digest])->fetch();
        if ($existing) {
            return [200, $existing];
        }
        // Keep only a temporary keyed counter, never the address or forwarding headers.
        $now = time();
        query($db, 'DELETE FROM rates WHERE received<=?', [$now - 86400]);
        $key = $db->query("SELECT value FROM config WHERE name='key'")->fetchColumn();
        if ($key === false) {
            $key = bin2hex(random_bytes(32));
            query($db, "INSERT INTO config(name,value) VALUES ('key',?)", [$key]);
        }
        $actor = hash_hmac('sha256', $_SERVER['REMOTE_ADDR'] ?? '', $key);
        $limits = query($db, 'SELECT COUNT(*) AS day, SUM(received>=CAST(? AS INTEGER)) AS recent
            FROM rates WHERE actor=?', [$now - 900, $actor])->fetch();
        if ($limits['day'] >= 20 || $limits['recent'] >= 5
            || $db->query('SELECT COUNT(*) FROM rates')->fetchColumn() >= 500
            || $db->query("SELECT COUNT(*) FROM challenges WHERE status='pending'")->fetchColumn() >= 2000) {
            reject(429, 'Submission limit reached. Try again later.');
        }
        query($db, 'INSERT INTO rates(actor,received) VALUES(?,?)', [$actor, $now]);
        $id = bin2hex(random_bytes(16));
        $when = timeNow();
        query($db, 'INSERT INTO challenges(id,digest,finding,type,evidence,argument,correction,submitted,updated)
            VALUES(?,?,?,?,?,?,?,?,?)', [$id,$digest,...array_values($fields),$when,$when]);
        return [201, ['id' => $id, 'status' => 'pending']];
    });
}

function readPublic(array $params): array
{
    if (count($params) > 1 || array_diff(array_keys($params), ['id','finding'])) {
        reject(400, 'Specify a single finding or receipt.');
    }
    if (isset($params['id'])) {
        $id = receipt($params['id']);
        $row = query(store(), 'SELECT id,status,submitted,updated,response FROM challenges WHERE id=?', [$id])->fetch();
        if (!$row) {
            reject(404, 'Receipt not found.');
        }
        return $row;
    }
    $params = isset($params['finding']) ? [finding($params['finding'])] : [];
    $sql = "SELECT id,finding,type,evidence,argument,correction,status,response,submitted,updated
        FROM challenges WHERE status IN ('published','upheld','corrected','unresolved')";
    $sql .= ($params ? ' AND finding=?' : '') . ' ORDER BY updated DESC, rowid DESC';
    return ['items' => query(store(), $sql, $params)->fetchAll()];
}

function respond(int $code, array $body): never
{
    http_response_code($code);
    echo json_encode($body, JSON_HEX_TAG | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    exit;
}

if (PHP_SAPI !== 'cli') {
    ini_set('display_errors', '0');
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    header('X-Robots-Tag: noindex, nofollow');
    header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
    try {
        if ($_SERVER['REQUEST_METHOD'] === 'GET') {
            $requested = $_GET;
            if (isset($_SERVER['HTTP_X_REVIEW_RECEIPT'])) {
                if ($requested) {
                    reject(400, 'Specify only one receipt.');
                }
                $requested = ['id' => $_SERVER['HTTP_X_REVIEW_RECEIPT']];
            }
            respond(200, readPublic($requested));
        }
        if ($_SERVER['REQUEST_METHOD'] === 'POST' && !$_GET) {
            respond(...submit(acceptRequest()));
        }
        header('Allow: GET, POST');
        reject(405, 'Unsupported request.');
    } catch (Rejection $e) {
        respond($e->getCode(), ['error' => $e->getMessage()]);
    } catch (Throwable $e) {
        respond(503, ['error' => 'Review service temporarily unavailable. Please try again later.']);
    }
}
