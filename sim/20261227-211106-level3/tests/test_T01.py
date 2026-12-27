import io
import unittest

from shelf import cli, config, models, server


def run_cli(*args):
    out = io.StringIO()
    code = cli.main(list(args), out)
    return code, out.getvalue().splitlines()


def add(title, author, **extra):
    body = {"title": title, "author": author}
    body.update(extra)
    return server.dispatch("POST", "/books", body)


class TestTagsAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lowered_and_deduplicated_in_order(self):
        status, book = add("Dune", "Herbert", tags=[" SF ", "classic", "sf", "Classic "])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = add("Dune", "Herbert")
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        self.assertEqual(add("A", "B", tags="sf"),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(add("A", "B", tags=[1]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(add("A", "B", tags=[""]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(add("A", "B", tags=["   "]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(add("A", "B", tags=["two words"]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(add("A", "B", tags=["x" * (config.MAX_TAG_LENGTH + 1)]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_maximum_length_is_fine(self):
        status, _ = add("A", "B", tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_tags_are_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(add("A", "B", tags=tags),
                         (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_toward_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        status, book = add("A", "B", tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(len(book["tags"]), config.MAX_TAGS)

    def test_limits_are_read_when_used(self):
        old = config.MAX_TAGS
        try:
            config.MAX_TAGS = 1
            self.assertEqual(add("A", "B", tags=["a", "b"]),
                             (400, {"error": "too many tags"}))
        finally:
            config.MAX_TAGS = old

    def test_books_can_be_filtered_by_tag_ignoring_case(self):
        add("Dune", "Herbert", tags=["sf"])
        add("Emma", "Austen", tags=["classic"])
        add("Foundation", "Asimov", tags=["SF", "classic"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Foundation"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        old = config.PAGE_SIZE
        try:
            config.PAGE_SIZE = 2
            add("B1", "x")
            add("T1", "x", tags=["hit"])
            add("B2", "x")
            add("T2", "x", tags=["hit"])
            add("T3", "x", tags=["hit"])
            _, page1 = server.dispatch("GET", "/books?tag=hit")
            _, page2 = server.dispatch("GET", "/books?tag=hit&page=2")
            self.assertEqual([b["title"] for b in page1], ["T1", "T2"])
            self.assertEqual([b["title"] for b in page2], ["T3"])
        finally:
            config.PAGE_SIZE = old

    def test_tags_route_counts_books_most_used_first(self):
        add("A", "x", tags=["zeta", "alpha"])
        add("B", "x", tags=["alpha", "beta"])
        add("C", "x", tags=["beta"])
        add("D", "x", tags=["gamma"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        counts = [(t["tag"], t["books"]) for t in data]
        self.assertEqual(counts, [("alpha", 2), ("beta", 2), ("gamma", 1), ("zeta", 1)])

    def test_tags_route_is_empty_without_tags(self):
        add("A", "x")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tag_options_after_the_author(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_are_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run_cli(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])
        self.assertEqual(models.BOOKS, [])

    def test_books_line_shows_tags_in_square_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")
        self.assertFalse(lines[1].endswith(" "))

    def test_books_with_tag_lists_only_those_books(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_command_prints_counts_in_tags_order(self):
        run_cli("add-book", "A", "x", "--tag", "beta")
        run_cli("add-book", "B", "x", "--tag", "alpha", "--tag", "beta")
        run_cli("add-book", "C", "x", "--tag", "alpha")
        run_cli("add-book", "D", "x", "--tag", "aardvark")
        _, lines = run_cli("tags")
        self.assertEqual(lines, ["alpha  2", "beta  2", "aardvark  1"])

    def test_help_lists_the_tags_command(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("tags:") for line in lines))


if __name__ == "__main__":
    unittest.main()
