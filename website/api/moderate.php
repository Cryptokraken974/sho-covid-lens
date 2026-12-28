<?php
declare(strict_types=1);

namespace CovidLens;

use PDO;
use RuntimeException;
use Throwable;

if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}
ini_set('display_errors', '0');
$api = getenv('CVL_API') ?: __DIR__ . '/challenges.php';
if (!is_file($api)) {
    fwrite(STDERR, "Set CVL_API to the absolute path of challenges.php.\n");
    exit(1);
}
require_once $api;

const ACTIONS = [
    'publish' => 'published',
    'accept' => 'published',
    'uphold' => 'upheld',
    'correct' => 'corrected',
    'unresolved' => 'unresolved',
    'decline' => 'declined',
];

function record(PDO $db, string $id): array
{
    $record = query($db, 'SELECT * FROM challenges WHERE id=?', [$id])->fetch();
    if (!$record) {
        reject(404, 'Receipt not found.');
    }
    unset($record['digest']);
    return $record;
}

function reviewKey(array $record): string
{
    return hash('sha256', json_encode($record, JSON_THROW_ON_ERROR));
}

function moderate(PDO $db, string $id, string $action, string $key): array
{
    $input = stream_get_contents(STDIN, 32769);
    $approval = json_decode($input, true, 4);
    if (strlen($input) > 32768 || !is_array($approval) || array_is_list($approval)
        || array_diff(array_keys($approval), ['response', 'argument', 'evidence', 'correction'])) {
        reject(422, 'Read a response JSON object from standard input.');
    }
    $response = clean($approval['response'] ?? null, 'response', 10, 3000);
    $next = ACTIONS[$action];
    return atomic($db, function () use ($db, $id, $next, $approval, $key, $response) {
        $row = record($db, $id);
        if (!hash_equals(reviewKey($row), $key)) {
            reject(409, 'Review the current revision via show and supply its reviewKey.');
        }
        if ($row['status'] === 'declined') {
            reject(409, 'Declined submissions were erased and cannot be restored.');
        }
        if ($next === 'declined') {
            $fields = ['evidence'=>'', 'argument'=>'', 'correction'=>''];
        } else {
            // Validate replacements and the current finding again before releasing text.
            $fields = values(array_replace($row, $approval));
        }
        $when = timeNow();
        $revision = $row['revision'] + 1;
        query($db, 'UPDATE challenges SET evidence=?, argument=?, correction=?, status=?,
              response=?, updated=?, revision=? WHERE id=?', [
            $fields['evidence'], $fields['argument'], $fields['correction'], $next,
            $response, $when, $revision, $id,
        ]);
        query($db, 'INSERT INTO audit(id,revision,updated,status,response) VALUES(?,?,?,?,?)',
            [$id, $revision, $when, $next, $response]);
        return ['id'=>$id, 'status'=>$next, 'updated'=>$when, 'revision'=>$revision];
    });
}

try {
    $cmd = $argv[1] ?? '';
    if (!in_array($cmd, ['list','show'], true) && !isset(ACTIONS[$cmd])) {
        throw new RuntimeException("Use list [all], show ID or publish|uphold|correct|unresolved|decline ID REVIEW_KEY with a JSON response on stdin.");
    }
    $db = store();
    if ($cmd === 'list') {
        $where = ($argv[2] ?? '') === 'all' ? '' : " WHERE status='pending'";
        $result = $db->query("SELECT id, finding, type, status, submitted, updated, revision FROM challenges"
            . $where . ' ORDER BY submitted,rowid')->fetchAll();
    } else {
        $id = receipt($argv[2] ?? null);
        if ($cmd === 'show') {
            $row = record($db, $id);
            $result = ['record'=>$row, 'reviewKey'=>reviewKey($row),
                'history'=>query($db, 'SELECT * FROM audit WHERE id=? ORDER BY revision', [$id])->fetchAll()];
        } else {
            $result = moderate($db, $id, $cmd, $argv[3] ?? '');
        }
    }
    echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR) . "\n";
} catch (Throwable $e) {
    $message = $e instanceof RuntimeException && !($e instanceof \PDOException)
        ? $e->getMessage() : 'Moderation failed. Check store permissions, SQLite and configuration.';
    fwrite(STDERR, $message . "\n");
    exit(1);
}
