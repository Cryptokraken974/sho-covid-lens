<?php
header('Cache-Control: no-store');
header('X-Frame-Options: DENY');
header('X-Robots-Tag: noindex, nofollow');
header("Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; script-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'");
header('Referrer-Policy: no-referrer');
?><!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Paper inbox · COVID Lens</title><link rel="icon" href="../mark.svg"><link rel="stylesheet" href="../main.css?v=ASSET_VERSION"><link rel="stylesheet" href="../admin.css?v=ASSET_VERSION"><script defer src="../admin.js?v=ASSET_VERSION"></script></head>
<body><div class="topbar"><div class="frame line"><a class="brand" href="../"><img src="../mark.svg" alt="" width="34" height="34"> COVID Lens</a><a href="../papers/">Papers ↗</a><button type="button" id="logout" hidden>Sign out</button></div></div>
<main class="frame">
<p id="alert" role="alert" hidden></p>
<form class="surface" id="login" method="post" action="../papers.php"><span class="over">Private workspace</span><h1>Paper inbox</h1>
<p>Sign in to review submissions and send studies for analysis.</p>
<input name="username" autocomplete="username" value="admin" hidden>
<label for="password">Admin password</label><input id="password" type="password" required autocomplete="current-password" maxlength="72">
<button class="btn primary" type="submit">Sign in →</button></form>
<section id="desk" hidden>
<div class="line heading"><div><span class="over">Private workspace</span><h1>Paper inbox</h1></div>
<div class="controls"><div id="worker"></div><button class="btn outline" id="refresh">Refresh</button></div></div>
<p class="muted" id="loadInfo" role="status"></p>
<div id="counts"></div>
<div class="workarea"><div class="surface inbox"><div class="filters">
<input type="search" id="search" placeholder="Search title, ID or link" aria-label="Search submissions">
<select id="stage" aria-label="Submission stage"></select></div>
<div id="items"></div></div>
<section class="surface" id="detail">
<div id="empty"><img src="../mark.svg" width="48" height="48" alt=""><h2>Choose a paper</h2><p>Review its source, choose the reports and decide what to reassess.</p></div>
<div hidden id="record">
<div class="line"><strong id="status"></strong><small id="date"></small></div>
<h2 id="paperTitle"></h2><a id="url" target="_blank" rel="noopener noreferrer nofollow"></a>
<p class="blocknote" id="reason"></p>
<section class="output" hidden id="analysis"><h3>Screening result</h3><div id="result"></div></section>
<div id="conflict" hidden>Another citation has the same identifier. Check the original and archive this duplicate, or correct its identifier.</div>
<fieldset id="fields">
<details id="edit"><summary>Edit citation</summary>
<label>Title<input id="title" maxlength="300"></label>
<label>Identifier or HTTPS link<input id="source" maxlength="1024"></label>
<small>Replace a publisher link with its DOI or PMID for automated retrieval. Changing the source resets the current screening.</small></details>
<fieldset><legend>What should be reassessed?</legend><div class="checks" id="targets"></div></fieldset>
<details id="reports"><summary id="reportCount">Choose related reports</summary><div id="reportList"></div></details>
<label>Private assessment<textarea id="notes" rows="4" maxlength="3000" placeholder="Assessment, evidence, changes needed or reason to keep the existing result"></textarea></label>
</fieldset>
<div class="controls" id="buttons"></div><p class="muted" id="hint"></p>
<details><summary>Decision history</summary><div id="history"></div></details>
</div></section></div>
<details class="account surface"><summary>Change admin password</summary><form method="post" action="../papers.php" id="rotate">
<input name="username" autocomplete="username" value="admin" hidden>
<label>Current password<input type="password" autocomplete="current-password" id="old" required></label>
<label>New password<input type="password" autocomplete="new-password" id="new" minlength="16" maxlength="72" required></label>
<label>Repeat password<input type="password" autocomplete="new-password" id="repeat" required></label>
<button class="btn outline">Change password and sign out</button></form></details>
</section>
</main></body></html>
