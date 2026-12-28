"""Offline JATS examples. No article text or dependencies on remote services."""

import unittest

from lens.extract import extract_jats


SAMPLE = b"""
<article xmlns:xlink="http://www.w3.org/1999/xlink">
  <front><article-meta>
    <article-id pub-id-type="pmid">123</article-id>
    <article-id pub-id-type="pmc">456</article-id>
    <article-id pub-id-type="doi">10.1111/A1</article-id>
    <permissions>
      <license><license-p>Example license.</license-p></license>
      <license xlink:href="https://example.test/terms"/>
    </permissions>
    <abstract><sec><title>Results</title><p>Two &amp; three</p></sec></abstract>
  </article-meta></front>
  <body>
    <p>Opening.</p>
    <sec id="s1"><title>Trial</title><p>Before <italic>child</italic>.</p>
      <sec id="s1.2"><title>Results</title>
        <p>Events in 11<xref ref-type="table-fn">2</xref> participants.</p>
        <p>Area in m<sup>2</sup>.</p>
        <table-wrap id="t1"><label>Table 1</label>
          <caption><title>Primary result</title></caption>
          <alternatives><graphic xlink:href="unread.jpg"/>
            <table><thead><tr><th>At<br/> day 7</th><th>N<break/>observed</th></tr></thead>
              <tbody><tr><td>Cases</td><td>44</td></tr>
                     <tr><td colspan="2">Note</td></tr></tbody></table>
          </alternatives>
          <table-wrap-foot><fn><p>Known observations only</p></fn></table-wrap-foot>
        </table-wrap>
      </sec>
      <p>After child.</p>
    </sec>
  </body>
  <back><app-group><app><supplementary-material>
    <media xlink:href="https://example.test/media/protocol.pdf?temporary=1"/>
  </supplementary-material></app></app-group></back>
  <floats-group><fig id="f1"><label>Figure 1</label><caption><title>Flow</title>
    <p>Enrollment.</p></caption></fig></floats-group>
</article>
"""


class JatsTests(unittest.TestCase):
    def test_namespace_wrappers_and_declared_external_dtd(self):
        target = extract_jats(SAMPLE)
        for prefix, suffix in (
            (b'<!DOCTYPE article PUBLIC "example" "archive.dtd">', b""),
            (
                b'<!DOCTYPE pmc-articleset SYSTEM "never-read.dtd"><pmc-articleset>',
                b"</pmc-articleset>",
            ),
            (b'<OAI-PMH xmlns="urn:example"><metadata>', b"</metadata></OAI-PMH>"),
        ):
            with self.subTest(prefix=prefix):
                self.assertEqual(extract_jats(prefix + SAMPLE + suffix), target)
        self.assertEqual(target["ids"], {"pmid": "123", "pmcid": "PMC456", "doi": "10.1111/a1"})
        self.assertEqual(target["abstract"], "Results Two & three")
        self.assertEqual(target["license"], "Example license.\nhttps://example.test/terms")

    def test_prose_in_order_with_distinct_nested_source_addresses(self):
        sections = extract_jats(SAMPLE)["sections"]
        self.assertEqual(
            [s["heading"] for s in sections],
            ["Article body", "Trial", "Trial › Results", "Trial", "Figure 1"],
        )
        self.assertEqual(sections[1]["text"], "Before child.")
        self.assertEqual(sections[2]["text"], "Events in 11 [2] participants.\n\nArea in m^(2).")
        self.assertIn("body/sec[1]/sec[1]", sections[2]["locator"])
        self.assertIn("#s1.2", sections[2]["locator"])
        self.assertEqual(sections[3]["text"], "After child.")
        self.assertEqual(sections[4]["text"], "Flow Enrollment.")
        self.assertEqual(len(sections), len({s["locator"] for s in sections}))

    def test_cells_and_supplement_inventory(self):
        doc = extract_jats(SAMPLE)
        self.assertEqual(len(doc["tables"]), 1)
        table = doc["tables"][0]
        self.assertEqual(table["label"], "Table 1")
        self.assertIn("#t1", table["locator"])
        self.assertEqual(table["caption"], "Primary result\nKnown observations only")
        self.assertEqual(table["rows"][0], ["At day 7", "N observed"])
        self.assertEqual(table["rows"][1], ["Cases", "44"])
        self.assertEqual(table["rows"][2], ["Note", ""])
        self.assertIn("Merged", " ".join(doc["warnings"]))
        self.assertEqual(doc["supplements"], ["protocol.pdf"])
        self.assertIn("not retrieved", " ".join(doc["warnings"]))

    def test_reserved_cells_do_not_duplicate_values_or_shift_groups(self):
        table = b"""<article><table-wrap><table>
          <tr><th rowspan="2">Arm</th><th colspan="2">Patients</th></tr>
          <tr><th>Before</th><th>After</th></tr>
          <tr><td>First</td><td>55</td><td>54</td></tr>
        </table></table-wrap></article>"""
        doc = extract_jats(table)
        self.assertEqual(
            doc["tables"][0]["rows"],
            [["Arm", "Patients", ""], ["", "Before", "After"], ["First", "55", "54"]],
        )
        broken = extract_jats(table.replace(b'colspan="2"', b'colspan="2000000000"'))
        self.assertEqual(broken["tables"][0]["rows"], [])
        self.assertIn("unsupported cell spans", " ".join(broken["warnings"]))

    def test_empty_body_and_image_only_table_are_explicit(self):
        doc = extract_jats(b"<article><table-wrap><graphic/></table-wrap></article>")
        self.assertEqual(doc["sections"], [])
        self.assertEqual(doc["tables"][0]["rows"], [])
        self.assertEqual(doc["license"], "")
        self.assertIn("body", " ".join(doc["warnings"]))
        self.assertIn("machine-readable", " ".join(doc["warnings"]))

    def test_unsafe_identifiers_are_omitted_and_text_is_inert(self):
        doc = extract_jats(b"""<article><front><article-meta>
          <article-id pub-id-type="pmid">22/5</article-id>
          <article-id pub-id-type="doi">javascript:alert()</article-id>
        </article-meta></front>
        <body><sec id="a &amp; b"><p>ab&#x202e;c<script>ignored</script>d</p></sec></body></article>""")
        self.assertEqual(doc["ids"], {})
        self.assertNotIn("#", doc["sections"][0]["locator"])
        self.assertEqual(doc["sections"][0]["text"], "abcd")

    def test_no_ambiguous_documents(self):
        for raw in (
            b"<article>",
            b"<error/>",
            b"<set>" + SAMPLE + SAMPLE + b"</set>",
            SAMPLE.replace(
                b"<article-meta>", b'<article-meta><article-id pub-id-type="pmid">2</article-id>'
            ),
            b"<article>" + b"<sec>" * 100 + b"</sec>" * 100 + b"</article>",
        ):
            with self.assertRaises(ValueError):
                extract_jats(raw)

    def test_reject_internal_and_external_entity_use(self):
        declarations = (
            '<!DOCTYPE article [<!ENTITY x "text">]>',
            '<!DOCTYPE article [<!ENTITY x SYSTEM "https://example.test/unread">]>',
            '<!DOCTYPE article SYSTEM "missing.dtd">',
        )
        for declaration in declarations:
            for encoding in ("utf-8", "utf-16"):
                with (
                    self.subTest(declaration=declaration, encoding=encoding),
                    self.assertRaises(ValueError),
                ):
                    extract_jats(
                        (declaration + "<article><body>&x;</body></article>").encode(encoding)
                    )
