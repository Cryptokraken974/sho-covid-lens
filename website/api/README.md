# Paper inbox

Visitors search the catalogue and submit a title with a research identifier or a public HTTPS link. A relevance note and a report selection are optional. Only the owner can release a citation or send a record to the research processor. No file uploads are accepted.

## Installation

1. Build the site using the [project instructions](../../README.md#build-the-public-site). Serve only `dist/covid19/` under `/covid19/` with HTTPS, PHP 8.2 or newer and PDO SQLite. Replace the old directory to remove retired pages. Preserve any previous database separately. Keep the queue CLI, research application, tests, credentials and backups outside every web directory.
2. Forward the original Host and Origin headers. Keep request bodies out of logs. Bypass caching for the admin page and `papers.php`. Enforce request limits at the web server too. If using a proxy, configure the server to obtain the client address only from trusted proxies.
3. Set `CVL_PAPERS_DIR` to an absolute private directory in the PHP web and CLI environments. Web PHP defaults to a directory named `covid19-papers` alongside the document root. Create it with mode 0700 under the service account. Protect the SQLite file with mode 0600. The CLI must run with appropriate access to the same store. Ensure no web alias serves this location.
4. Set `CVL_API` for the CLI to the absolute path of the deployed `papers.php` beside `catalogue.json`. Initialize once using a new random password of 20 to 72 bytes on standard input. For example, from a private terminal at the repository root run

```sh
python3 -c 'import getpass,sys; sys.stdout.write(getpass.getpass("Initial password: "))' | php website/api/queue.php init
```

5. Sign in at `/covid19/admin/`. Use **Change admin password** to rotate credentials. To recover access from the server, repeat the initialization command with `reset` in place of `init`. Both password changes and resets invalidate active sessions. Store the new password in a password manager.

## Research processor

Run the processor from a private installation with Python, the built site, the research dependencies and an approved local archive. Set `LENS_DATA_DIR` to the private research data directory. Keep the local report definitions and built dashboards in sync with the deployed version.

Set `CVL_QUEUE_COMMAND` to a fixed command that runs the private queue CLI. On a single machine with the same environment it can be `php /absolute/path/to/website/api/queue.php`. On separate systems use a restricted authenticated transport that accepts only the appended command `claim` or `finish` and forwards standard input and output unchanged. The remote CLI needs the store and API environment variables above. Never expose the queue over HTTP.

Schedule `python3 website/api/worker.py` every few minutes. Each run processes at most three approved jobs. The owner sees the latest check-in in the inbox. A job interrupted for ten minutes can be claimed again. The queue accepts results only for an active lease. Cancellation prevents a late result from being published to the inbox.

## Reviewing submissions

- Treat every citation and note as untrusted. Verify the destination, identifiers, version, title and relevance. An exact link or identifier match blocks a second submission. Long matching titles and known alternate identifiers provide additional checks. Different versions and links can still require manual comparison.
- Select the relevant reports and the reassessment targets, then choose **Send to analysis**. The private processor uses supported identifiers to retrieve available records. It reports coverage, possible overlaps, applicable numerical checks and questions for the selected analysis. Other HTTPS links require manual review. A failed or partial extraction leaves the scientific question open.
- Inspect the source and record a private assessment. **Publish citation** adds the reviewed title, link, identifier and report associations to the public library. Notes, visitor comments, screening output and history remain private. Archiving or requeueing a previously published submission hides its citation. Restoring an archived entry returns it to the private inbox.
- Update calculations, text, graphs, tests and report snapshots in a reviewed release when justified. Screening and citation publication cannot change an estimate or conclusion.

## Abuse controls and testing

The service checks the request origin, signed expiring form tokens, elapsed time, a hidden field and rolling request limits. It uses keyed address digests for throttling. Submission limits are four attempts per address in 15 minutes, twelve per day and 300 in total per day. These measures reduce automated traffic. A human still decides what reaches analysis or publication.

Run the [release checks](../../README.md#verify-the-release). Use temporary stores and synthetic records for testing. The admin browser test exercises sign-in, processing, citation publication and withdrawal without using a production inbox.
