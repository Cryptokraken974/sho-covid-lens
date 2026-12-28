"""Offline publication-provider tests. All records below are synthetic."""

from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from lens import publications as pub


def article(key="12", relation="ErratumIn", relation_id="99", pub_type="Journal Article"):
    return f"""<PubmedArticle>
    <MedlineCitation>
      <PMID>{key}</PMID>
      <Article>
        <Journal><JournalIssue><PubDate><Year>2022</Year><Month>Apr</Month></PubDate></JournalIssue>
          <ISOAbbreviation>Example</ISOAbbreviation></Journal>
        <ArticleTitle>A <i>formatting</i> example</ArticleTitle>
        <ArticleDate><Year>2022</Year><Month>02</Month><Day>03</Day></ArticleDate>
        <AuthorList>
          <Author><LastName>Rivera</LastName><Initials>J</Initials></Author>
          <Author><CollectiveName>Test Team</CollectiveName></Author>
        </AuthorList>
        <PublicationTypeList><PublicationType>{pub_type}</PublicationType></PublicationTypeList>
        <Abstract><AbstractText Label="Results">One <b>two</b>.</AbstractText>
        <AbstractText>Three.</AbstractText></Abstract>
      </Article>
      <CommentsCorrectionsList>
        <CommentsCorrections RefType="{relation}"><PMID>{relation_id}</PMID></CommentsCorrections>
      </CommentsCorrectionsList>
    </MedlineCitation>
    <PubmedData><ArticleIdList>
      <ArticleId IdType="doi">10.1234/Ex(12)-2</ArticleId>
      <ArticleId IdType="pmc">PMC77</ArticleId>
    </ArticleIdList></PubmedData>
    </PubmedArticle>"""


def xml(*records):
    return ("<PubmedArticleSet>" + "".join(records) + "</PubmedArticleSet>").encode()


FOUND = b'{"esearchresult":{"count":"1","idlist":["12"]}}'


@patch("lens.publications.fetch")
class PublicationTests(TestCase):
    def test_metadata_and_exact_bytes(self, fetch):
        body = xml(article())
        fetch.return_value = body
        meta, url, raw = pub.get_publication("12")
        self.assertEqual(fetch.call_args.args[0], url)
        self.assertEqual(raw, body)
        self.assertEqual(
            meta,
            {
                "id": "12",
                "title": "A formatting example",
                "venue": "Example",
                "authors": "Rivera J, Test Team",
                "published": "2022-02-03",
                "pmcid": "PMC77",
                "doi": "10.1234/Ex(12)-2",
                "abstract": "Results\nOne two.\n\nThree.",
                "status": "updated",
                "related": [{"id": "99", "relation": "ErratumIn"}],
                "url": "https://pubmed.ncbi.nlm.nih.gov/12/",
            },
        )

    def test_identifier_queries(self, fetch):
        for query, term in [
            ("12", "12[PMID]"),
            ("pmid: 12", "12[PMID]"),
            ("https://pubmed.ncbi.nlm.nih.gov/12/?ref=example", "12[PMID]"),
            ("PMCID: 77", "PMC77"),
            ("pmc77", "PMC77"),
            ("https://pmc.ncbi.nlm.nih.gov/articles/PMC77/", "PMC77"),
            ("https://doi.org/10.1234/Ex%2812%29-2", '"10.1234/Ex(12)-2"[AID]'),
            ("doi:10.1234/ex(12)-2", '"10.1234/ex(12)-2"[AID]'),
        ]:
            with self.subTest(query=query):
                fetch.reset_mock()
                fetch.side_effect = [FOUND, xml(article())]
                self.assertEqual(pub.search(query)["items"][0]["id"], "12")
                search_url = urlsplit(fetch.call_args_list[0].args[0])
                self.assertEqual(search_url.hostname, "eutils.ncbi.nlm.nih.gov")
                self.assertEqual(parse_qs(search_url.query)["term"], [term])

    def test_exact_lookup_rejects_near_matches(self, fetch):
        for query in ("PMC78", "10.1234/ex-12-2", "13"):
            fetch.side_effect = [FOUND, xml(article())]
            self.assertEqual(pub.search(query), {"total": 0, "items": []})

    def test_precedence_and_direction(self, fetch):
        for relation, publication_type, expected in [
            ("RetractionOf", "Journal Article", "retraction"),
            ("RetractionIn", "Journal Article", "retracted"),
            ("ErratumIn", "Retracted Publication", "retracted"),
            ("CommentIn", "Retraction Notice", "retraction"),
            ("ErratumFor", "Journal Article", "correction"),
            ("CommentIn", "Published Erratum", "correction"),
            ("CommentIn", "Journal Article", "indexed"),
        ]:
            with self.subTest(relation=relation, publication_type=publication_type):
                fetch.return_value = xml(article(relation=relation, pub_type=publication_type))
                meta, _, _ = pub.get_publication("12")
                self.assertEqual(meta["status"], expected)

    def test_pagination_order_and_query_encoding(self, fetch):
        query = "COVID-19 [Title] & 2022"
        fetch.side_effect = [
            b'{"esearchresult":{"count":"12","idlist":["23","12"]}}',
            xml(article(), article("23")),
        ]
        result = pub.search(query, page=2)
        params = parse_qs(urlsplit(fetch.call_args_list[0].args[0]).query)
        self.assertEqual([x["id"] for x in result["items"]], ["23", "12"])
        self.assertEqual(result["total"], 12)
        self.assertEqual(params["term"], [query])
        self.assertEqual(params["retstart"], ["10"])
        self.assertEqual(params["retmax"], ["10"])

    def test_minimal_record(self, fetch):
        fetch.return_value = xml("""<PubmedArticle><MedlineCitation><PMID>12</PMID><Article>
            <Journal><JournalIssue><PubDate><MedlineDate>2020 Spring</MedlineDate></PubDate>
            </JournalIssue></Journal><ArticleTitle>Example</ArticleTitle>
            </Article></MedlineCitation></PubmedArticle>""")
        meta, _, _ = pub.get_publication("12")
        for field in ("pmcid", "abstract", "authors", "doi", "venue"):
            self.assertEqual(meta[field], "")
        self.assertEqual(meta["published"], "2020")

    def test_bad_inputs_do_not_fetch(self, fetch):
        for key in ("12,13", "invalid", "0", "PMID:12", "id=50", ""):
            with self.assertRaises(ValueError):
                pub.get_publication(key)
        for query, page in [("COVID", 0), ("COVID", 1001), ("", 1), ("https://example.org", 1)]:
            with self.assertRaises(ValueError):
                pub.search(query, page)
        fetch.assert_not_called()

    def test_bad_provider_responses(self, fetch):
        for payload in (b"{}", b"html", b'{"esearchresult":{"count":"1","idlist":["1,2"]}}'):
            fetch.return_value = payload
            with self.assertRaises(ValueError):
                pub.search("example")
        for payload in (
            b"invalid",
            b"<html/>",
            b"<!ENTITY test>",
            xml(),
            xml(article("34")),
            xml(article(), article()),
        ):
            fetch.return_value = payload
            with self.assertRaises(ValueError):
                pub.get_publication("12")

    def test_empty_search(self, fetch):
        fetch.return_value = b'{"esearchresult":{"count":"0","idlist":[]}}'
        self.assertEqual(pub.search("no match"), {"total": 0, "items": []})
        fetch.assert_called_once()
