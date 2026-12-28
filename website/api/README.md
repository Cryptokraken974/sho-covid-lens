# Evidence challenges

Anyone can submit a public source, a reason to question a specific finding and a proposed correction. Keep patient details, personal information, unpublished records, signed download URLs and credentials out of submissions. The service accepts plain text and one HTTPS link. It never downloads evidence or accepts attachments. People review sources and decide what to publish.

## Install

1. Use PHP 8.2 or newer with PDO SQLite. Put `challenges.php` beside `findings.json` in the website directory. The JSON file must be an array of the finding IDs offered in the review form.
2. Use HTTPS. Forward the original Host and Origin headers. Do not cache API responses or add permissive cross-origin headers. Avoid logging request bodies or query strings, including receipt IDs. Consider a separate web server request limit to block abusive traffic before it reaches PHP.
3. By default the service creates a directory named `covid19-review` alongside the document root. To use another private location, set the web PHP environment variable `CVL_REVIEW_DIR` to an absolute directory outside every served directory. Ensure only the web process and authorized operators can access it. Use mode 0700 for the directory and 0600 for its database. Confirm there are no aliases exposing the location. The application rejects a store under the document root or one accessible by group or other users.
4. Keep `moderate.php` and the tests outside web space. Use the same operating system account for moderation and the web process or a tightly controlled equivalent. There is no public management API. The CLI requires `CVL_REVIEW_DIR` set to the existing store and `CVL_API` set to the absolute path of `challenges.php` if it is in a separate directory.
5. Check that a GET to `challenges.php` returns JSON. An empty installation returns `{"items":[]}`. This initializes the database. Test submissions and moderation in a disposable local environment.

### Local tests

Run `python3 test_api.py -v` in this directory with PHP available on PATH. The standard library tests start a temporary loopback PHP server, use an isolated database and remove it afterward. The tests cover input validation, status visibility, cross-origin rejection, retries, rate limits, file permissions, moderation and takedown.

## Moderation

Run the following on the server in the directory containing the CLI. Configure the environment variables above first.

```sh
php moderate.php list
php moderate.php list all
php moderate.php show "$ID"
```

By default `list` includes the queue awaiting review. Use `list all` for the whole register. Set `ID` to the receipt of the item you want to check. The `show` output includes the current content, decision history and a `reviewKey` for this revision. Set `KEY` to that value after checking the submission. A later edit invalidates the previous key.

1. Treat the URL and all text as untrusted. Check the hostname, publication, version, date, exact page or table, population and measurement. Links are checked for format only. Use appropriate isolation when examining unknown destinations.
2. Remove personal details, confidential material, unsafe links, inappropriate quotations and unsupported allegations. Decline spam and off-topic content. Keep replies suitable for public release even when declining.
3. Verify the proposed change against the source. When evidence warrants a change, publish a versioned correction to the site and cite its location in the reply. A decision in the queue does not change the underlying finding.
4. Issue a decision. A second reviewer can check contested decisions against the same source. Avoid claims about a person's intent without direct evidence.

| Action | Result |
| --- | --- |
| `publish` or `accept` | Make the reviewed challenge and your reply public while the finding remains under review |
| `uphold` | Publish an explanation of why the original finding stands |
| `correct` | Publish an explanation of the correction made to the finding |
| `unresolved` | Publish the remaining point of uncertainty and identify missing evidence |
| `decline` | Withhold or withdraw the submission and erase its evidence link, argument and proposed correction. This is final. A reason remains available by receipt |

Provide a JSON object on standard input. The public `response` field is mandatory and must contain 10 to 3,000 characters. For publication, include optional replacement values for `argument`, `correction` or `evidence` to redact content. Omitted fields retain the current text. Review the full submission before using any action that makes it public.

```sh
php moderate.php publish "$ID" "$KEY" <<'JSON'
{"response":"The source is relevant. We are checking the table against the supplementary material."}
JSON
```

To resolve a published challenge later, run `show` again, review the new revision and use its new key with the selected action. Responses and revision times remain in the local audit log. The public listing displays the latest decision. The CLI never needs a publicly exposed password or an administration endpoint.

## API contract

- `GET challenges.php` returns `{"items":[...]}` sorted by most recent decision. `GET challenges.php?finding=ID` restricts the result to one known finding. Each public item contains `id`, `finding`, `type`, `evidence`, `argument`, `correction`, `submitted`, `updated`, `status` and `response`. Render strings as text. Use external links with `rel="noopener noreferrer nofollow ugc"`.
- `POST challenges.php` accepts same-origin JSON up to 32 KiB. Send `Content-Type: application/json`. Required fields are `finding`, `type` (source, data, method, interpretation or other), `evidence` (public HTTPS URL up to 2,048 bytes), `argument` (20–3,000 characters) and `correction` (10–1,500 characters). Leave `website` empty. HTTP 201 returns `{"id":"…","status":"pending"}`. An identical retry returns the existing receipt and current status with HTTP 200.
- `GET challenges.php` with `X-Review-Receipt: RECEIPT` (preferred to keep receipts out of access log URLs) or `GET challenges.php?id=RECEIPT` returns only `id`, `submitted`, `updated`, `status` and `response`. The ID is a random 32-character hexadecimal string. Save the receipt privately for status checks. Anyone holding it can read the reply. Published items also show their receipt ID. Pending and declined submissions never appear in the public list.
- Status values are `pending`, `published`, `upheld`, `corrected`, `unresolved` and `declined`. Timestamps use UTC. JSON errors have a single `error` field and an appropriate 4xx or 5xx status. Rate limits return HTTP 429.

## Data handling

The form uses no accounts or cookies. Submissions and moderator actions persist in the database. Requests containing contact information can still slip through automated checks. Review every field manually. The service records no raw IP address in its database. It uses a keyed pseudonymous counter for the connection address and discards counters older than 24 hours on a subsequent new submission. Hosting logs are managed separately.

The default limits allow five new submissions in 15 minutes and 20 in 24 hours per connection address, plus 500 sitewide in 24 hours and at most 2,000 pending. Shared connections can share a limit. Exact retries are deduplicated against the original submission digest. A decline keeps a receipt, classification, digest, timestamps and decision history.

Restrict access to backups, set an appropriate retention schedule and check the queue regularly. Never publish or commit the database, its journal files, server logs, review keys or unmoderated submissions.
