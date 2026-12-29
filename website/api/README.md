# Paper inbox

Visitors search the catalogue and submit a title with a research identifier or a public HTTPS link. A relevance note and a report selection are optional. The owner reviews each submission manually and decides whether to release its citation. The website has no controls for starting research jobs. No file uploads are accepted.

## Installation

1. Build the site using the [project instructions](../../README.md#build-the-public-site). Serve only `dist/covid19/` under `/covid19/` with HTTPS, PHP 8.2 or newer and PDO SQLite. Replace the old directory to remove retired pages. Preserve any previous database separately. Keep the queue CLI, research application, tests, credentials and backups outside every web directory.
2. Forward the original Host and Origin headers. Keep request bodies out of logs. Bypass caching for `papers.php`. Enforce request limits at the web server too. If using a proxy, configure the server to obtain the client address only from trusted proxies.
3. Set `CVL_PAPERS_DIR` to an absolute private directory in the PHP web and CLI environments. Web PHP defaults to a directory named `covid19-papers` alongside the document root. Create it with mode 0700 under the service account. Protect the SQLite file with mode 0600. The CLI must run with appropriate access to the same store. Ensure no web alias serves this location.
4. Set `CVL_API` for the CLI to the absolute path of the deployed `papers.php` beside `catalogue.json`. Check that the library loads. On an upgrade, replace the entire web distribution and the private CLI together. Run `php website/api/queue.php retire-password` in the CLI environment once to delete legacy password hashes and sessions. This leaves submissions, assessments and form signing intact.
5. Check that the previous administration page and its assets have been removed from the server and any caches. Public POST requests accept only `check` and `submit`. Management operations exist exclusively in the private CLI.

## Owner workspace

Run `node website/desk/server.cjs /absolute/path/to/inbox.config.json` on a private host using Node.js 22.12 or later. Keep the entire desk and its configuration outside the web root. The server binds to IPv4 loopback. Assign a dedicated, private HTTPS origin through a trusted authenticating reverse proxy. Restrict access to the owner's account. The application does not issue login cookies or accept passwords.

Keep the following JSON settings in a file readable only by the service account.

| Field | Value |
| --- | --- |
| `host` | Exact proxy hostname with port if nonstandard, without the scheme |
| `port` | Local listening port between 1024 and 65535 |
| `owner` | Exact account login recognized by the proxy |
| `identityHeader` | Name of the verified login header set by the proxy |
| `route` | Random 32 bytes encoded as 64 lowercase hex characters, private to the proxy and backend |
| `publicDir` | Absolute local path to the built site for shared styles, logo and fonts |
| `command` | Fixed JSON array with the absolute executable and arguments invoking the queue CLI with `manage` on the storage host |

The proxy must strip any client-supplied identity headers and set its own verified login on every request. Preserve the original Host and Origin, set the forwarded protocol to HTTPS and prepend the private route segment to the upstream path. The route belongs only in the proxy configuration and backend settings. Do not send it to the browser. Restrict local access to the service host. Disable request logging for private paths, headers and bodies. Keep the workspace separate from all public origins.

Use an authenticated transport for the management command. It exchanges JSON over standard input and output. Never interpolate request fields into the command. Verify that missing or different identities, untrusted origins, direct requests to the local root and attempts to manage submissions through the public API are denied.

## Manual review only

The public form stores submissions in the inbox. The private workspace can list, edit, publish, archive and restore them. It cannot start research, download papers or schedule work on another device. The owner can inspect a source by opening its link.

When upgrading, disable any previously scheduled intake worker. The private CLI never issues work to old clients and ignores late screening results. Existing review notes and historical results remain private. Any unfinished submission appears under **New** for manual review.

## Reviewing submissions

- Treat every citation and note as untrusted. Verify the destination, identifiers, version, title and relevance. An exact link or identifier match blocks a second submission. Long matching titles and known alternate identifiers provide additional checks. Different versions and links can still require manual comparison.
- Select any related reports and inspect the source. Use **Save privately** to keep an assessment in progress. Save a corrected identifier before publishing.
- Enter a private assessment and confirm **Publish citation** to release the title, link, identifier and report associations. Visitor comments, editorial notes and decision history stay private. **Archive** hides the citation. Restoring an archived entry returns it to **New**.
- Update calculations, text, graphs, tests and report snapshots in a separate reviewed release when justified. Publishing a citation leaves existing analyses unchanged.

## Abuse controls and testing

The service checks the request origin, signed expiring form tokens, elapsed time, a hidden field and rolling request limits. It uses keyed address digests for throttling. Submission limits are four attempts per address in 15 minutes, twelve per day and 300 in total per day. These measures reduce automated traffic. Every submission needs manual approval for publication.

Run the [release checks](../../README.md#verify-the-release). Use temporary stores and synthetic records for testing. The admin browser test exercises proxy identity checks, cross-origin rejection, blocked research requests, manual publication and withdrawal without using a production inbox.
