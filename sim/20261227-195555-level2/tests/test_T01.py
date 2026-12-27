"""Book tags: POST /books tags, GET /books?tag=, GET /tags, and the commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, tags=None, title="Dune", author="Herbert"):
        body = {"title": title, "author": author}
        if tags is not None:
            body["tags"] = tags
        return server.dispatch("POST", "/books", body)

    def test_tags_are_stripped_lowered_and_deduplicated_in_order(self):
        status, book = self.post_book([" SF ", "classic", "sf", "Classic "])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = self.post_book()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad_lists = ["sf", [1], ["ok", None], [""], ["   "], ["two words"], ["x" * 21]]
        for tags in bad_lists:
            status, data = self.post_book(tags)
            self.assertEqual(status, 400, tags)
            self.assertEqual(data, {"error": "tags must be a list of words"}, tags)
        self.assertEqual(models.BOOKS, [])

    def test_the_tag_length_limit_is_read_from_config(self):
        with mock.patch.object(config, "MAX_TAG_LENGTH", 3):
            self.assertEqual(self.post_book(["abc"])[0], 201)
            status, data = self.post_book(["abcd"])
            self.assertEqual((status, data), (400, {"error": "tags must be a list of words"}))

    def test_too_many_different_tags_are_refused(self):
        status, data = self.post_book(["a", "b", "c", "d", "e", "f"])
        self.assertEqual((status, data), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])
        # Repeats do not count towards the limit.
        self.assertEqual(self.post_book(["a", "b", "c", "d", "e", "A"])[0], 201)

    def test_the_tag_count_limit_is_read_from_config(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            self.assertEqual(self.post_book(["a", "b"]), (400, {"error": "too many tags"}))

    def test_filter_by_tag_ignores_case(self):
        self.post_book(["sf"], title="Dune")
        self.post_book(["cook"], title="Salt")
        self.post_book(["SF"], title="Foundation")
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(len(books), 3)
        status, found = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in found], ["Dune", "Foundation"])

    def test_paging_with_a_tag_counts_only_books_with_it(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.post_book(["sf"], title="Dune")
            self.post_book(["cook"], title="Salt")
            self.post_book(["sf"], title="Foundation")
            _, second = server.dispatch("GET", "/books?tag=sf&page=2")
            self.assertEqual([b["title"] for b in second], ["Foundation"])

    def test_get_tags_counts_and_orders(self):
        self.post_book(["sf", "classic"], title="Dune")
        self.post_book(["classic", "zen"], title="Zen")
        self.post_book(["sf", "art"], title="Foundation")
        status, tags = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in tags],
            [("classic", 2), ("sf", 2), ("art", 1), ("zen", 1)],
        )

    def test_get_tags_is_empty_when_no_book_has_a_tag(self):
        self.post_book()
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

    def test_too_many_tags_on_the_command_line(self):
        args = ["add-book", "Dune", "Herbert"]
        for tag in ["a", "b", "c", "d", "e", "f"]:
            args += ["--tag", tag]
        code, lines = run_cli(*args)
        self.assertEqual((code, lines), (1, ["not added: too many tags"]))

    def test_books_lines_show_tags_in_square_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Salt", "Kurlansky")
        _, lines = run_cli("books")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" [sf, classic]"))
        self.assertTrue(lines[1].startswith("2  Salt, by Kurlansky"))
        self.assertFalse(lines[1].endswith("]"))

    def test_books_with_tag_lists_only_those(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Salt", "Kurlansky", "--tag", "food")
        code, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_command_prints_counts_in_order(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Foundation", "Asimov", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic", "--tag", "art")
        _, lines = run_cli("tags")
        self.assertEqual(lines, ["classic  2", "sf  2", "art  1"])

    def test_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("tags: list the tags", text)
        self.assertIn("[--tag WORD", text)


if __name__ == "__main__":
    unittest.main()
