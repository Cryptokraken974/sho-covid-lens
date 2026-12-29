"""Public evidence library and two-step paper submission form."""

from visuals import icon


def page():
    return f"""
<div class="wrap papers-page">
  <div class="headrow paper-intro">
    <h1>Papers &amp; studies</h1>
    <p>Find the original sources behind our reports or suggest a study for review.</p>
    <a class="paper-jump" href="#library">Browse sources ↓</a>
  </div>
  <noscript><p>Enable JavaScript to search the library and submit a paper.</p></noscript>
  <div class="papers-layout">
    <section class="viz paper-library" aria-label="Evidence library" id="library">
      <div class="paper-filters" role="search" aria-label="Search the evidence library">
        <label class="search paper-search">
          {icon("search")}<input type="search" autocomplete="off" id="paper-search"
          aria-label="Search papers" placeholder="Search by title, DOI, PMID or trial ID">
        </label>
        <div class="paper-selects">
          <select id="paper-kind" aria-label="Document type"><option value="">All types</option></select>
          <select id="paper-filter-report" aria-label="Filter by report"><option value="">All reports</option></select>
          <select id="paper-sort" aria-label="Sort papers">
            <option value="recent">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="title">Title A–Z</option>
          </select>
        </div>
        <div class="topic-tabs paper-stages" role="group" aria-label="Review status" id="paper-stages"></div>
      </div>
      <div class="paper-meta">
        <p id="paper-count" tabindex="-1" role="status">Loading the library…</p>
        <button type="button" class="reset" id="paper-reset" hidden>Clear filters</button>
      </div>
      <p class="paper-message" id="paper-load-error" hidden role="alert"></p>
      <button type="button" class="btn outline" id="paper-retry" hidden>Try again</button>
      <template id="paper-document-icon">{icon("Method")}</template>
      <div id="paper-results"></div>
      <div class="paper-paging" id="paper-paging" hidden>
        <button type="button" class="btn outline" id="paper-previous">{icon("back")} Previous</button>
        <output id="paper-page"></output>
        <button type="button" class="btn outline" id="paper-next">Next {icon("next")}</button>
      </div>
    </section>
    <aside class="paper-aside">
      <section id="submit" class="paper-panel" aria-labelledby="paper-heading">
        <div class="paper-top">
          <div class="flag"><i></i> Contribute a source</div>
          <h2 id="paper-heading">Submit a paper</h2>
          <p>First we’ll check the library and the submission queue for a match.</p>
        </div>
        <div class="paper-body">
          <form id="paper-form" method="post" autocomplete="off">
            <fieldset id="paper-fields" disabled>
              <div id="paper-start">
                <label for="paper-source">Identifier or public link</label>
                <input id="paper-source" name="source" required maxlength="1024" type="text"
                  spellcheck="false" autocapitalize="off" placeholder="DOI, PMID, PMC, NCT or https://…"
                  aria-describedby="paper-source-hint">
                <p id="paper-source-hint" class="muted">Use one public source. No file uploads or private links.</p>
              </div>
              <div id="paper-verified" hidden>
                <div class="paper-source-row"><strong>Source</strong><button type="button" class="reset" id="paper-edit">Change</button></div>
                <p id="paper-source-label"></p>
              </div>
              <div id="paper-details" hidden>
                <p class="paper-ok">{icon("check")} No duplicate found</p>
                <label for="paper-title">Paper title</label>
                <textarea id="paper-title" name="title" rows="2" required minlength="5" maxlength="300" disabled></textarea>
                <div class="paper-message" id="paper-similar" aria-live="polite" hidden></div>
                <label for="paper-report">Related report <small>Optional</small></label>
                <select id="paper-report" name="report" disabled><option value="">Choose if relevant</option></select>
                <label for="paper-reason">What should we check? <small>Optional</small></label>
                <textarea id="paper-reason" name="reason" rows="3" maxlength="1500" disabled
                  placeholder="A result, table or question for the reviewer"></textarea>
                <label class="paper-consent">
                  <input id="paper-consent" required type="checkbox" name="consent" disabled>
                  <span>I have excluded personal and confidential information.</span>
                </label>
              </div>
              <label hidden>Leave this field empty<input type="text" name="website" tabindex="-1"></label>
              <p class="paper-message" id="paper-error" role="alert" hidden></p>
              <button type="submit" class="btn primary" id="paper-send">Check for duplicates</button>
            </fieldset>
          </form>
          <div id="paper-answer" tabindex="-1" hidden>
            <h3 id="paper-feedback"></h3>
            <p id="paper-explanation"></p>
            <div id="paper-match"></div>
            <button type="button" class="btn outline" id="paper-another">Check another paper</button>
          </div>
          <p id="paper-service" hidden role="alert" class="paper-message"></p>
          <p class="paper-disclosure">No account needed. A reviewer decides what enters the library. We may check the paper using public bibliographic services.</p>
        </div>
      </section>
      <details class="paper-key">
        <summary>What do the labels mean?</summary>
        <p><b>Cited</b> means a report references the source for context or background.</p>
        <p><b>Assessed</b> means we used the source in an analysis, benchmark or editorial assessment. We may have checked only part of the document.</p>
      </details>
    </aside>
  </div>
</div>"""
