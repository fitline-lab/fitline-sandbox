import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book", author="Ann"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book["id"]


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def ids_in(path):
    _, books = server.dispatch("GET", path)
    return [b["id"] for b in books]


class TestChangeBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_update_changes_title_and_answers_the_book(self):
        book_id = new_book("Old")
        status, data = server.dispatch("POST", "/books/update", {"id": book_id, "title": "New"})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book_id)
        self.assertEqual(data["title"], "New")
        self.assertEqual(data["author"], "Ann")

    def test_update_changes_author_and_tags(self):
        book_id = new_book()
        status, data = server.dispatch(
            "POST", "/books/update", {"id": book_id, "author": "Bo", "tags": ["Fantasy"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["author"], "Bo")
        self.assertEqual(data["tags"], ["fantasy"])

    def test_update_unknown_id_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": 99, "title": "X"}),
            (404, {"error": "no such book"}),
        )

    def test_update_with_none_of_the_three_is_400(self):
        book_id = new_book()
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": book_id}),
            (400, {"error": "nothing to change"}),
        )

    def test_update_empty_title_or_author_is_400_and_changes_nothing(self):
        book_id = new_book("Keep", "Ann")
        status, data = server.dispatch(
            "POST", "/books/update", {"id": book_id, "title": "", "author": "Bo"}
        )
        self.assertEqual((status, data), (400, {"error": "title and author are needed"}))
        self.assertEqual(models.find_book(book_id).title, "Keep")
        self.assertEqual(models.find_book(book_id).author, "Ann")

    def test_update_too_long_title_is_400(self):
        book_id = new_book()
        status, data = server.dispatch(
            "POST", "/books/update", {"id": book_id, "title": "x" * (config.MAX_TITLE_LENGTH + 1)}
        )
        self.assertEqual((status, data), (400, {"error": "the title is too long"}))

    def test_bad_tags_in_update_change_nothing(self):
        book_id = new_book("Keep")
        status, _ = server.dispatch(
            "POST", "/books/update", {"id": book_id, "title": "Changed", "tags": ["two words"]}
        )
        self.assertEqual(status, 400)
        self.assertEqual(models.find_book(book_id).title, "Keep")


class TestRemoveBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_answers_the_book_and_takes_it_off_the_list(self):
        book_id = new_book("Gone")
        status, data = server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book_id)
        self.assertEqual(data["title"], "Gone")
        self.assertNotIn(book_id, ids_in("/books"))

    def test_removing_twice_is_404(self):
        book_id = new_book()
        server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual(
            server.dispatch("POST", "/books/remove", {"id": book_id}),
            (404, {"error": "no such book"}),
        )

    def test_a_lent_book_is_not_removed(self):
        book_id = new_book()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": new_member()})
        self.assertEqual(
            server.dispatch("POST", "/books/remove", {"id": book_id}),
            (409, {"error": "the book is out"}),
        )
        self.assertIn(book_id, ids_in("/books"))

    def test_removed_book_cannot_be_changed(self):
        book_id = new_book()
        server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": book_id, "title": "X"}),
            (404, {"error": "no such book"}),
        )

    def test_ids_are_never_given_again_after_a_removal(self):
        first = new_book()
        server.dispatch("POST", "/books/remove", {"id": first})
        second = new_book()
        self.assertGreater(second, first)

    def test_ids_are_not_reused_even_when_the_last_book_is_removed(self):
        ids = []
        for _ in range(3):
            book_id = new_book()
            ids.append(book_id)
            server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual(len(set(ids)), 3)

    def test_removed_lists_latest_first(self):
        a, b = new_book("A"), new_book("B")
        server.dispatch("POST", "/books/remove", {"id": a})
        server.dispatch("POST", "/books/remove", {"id": b})
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in data], [b, a])

    def test_removed_keeps_only_the_last_keep_removed(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        ids = [new_book("Book %d" % i) for i in range(12)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual([book["id"] for book in data], list(reversed(ids))[:10])

    def test_removed_books_are_in_the_removed_store(self):
        book_id = new_book()
        server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertIn(book_id, [b.id for b in models.REMOVED])
        self.assertIn(models.REMOVED, models.STORES)


class TestChangeBookCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_book_prints_removed(self):
        book_id = new_book()
        self.assertEqual(run_cli("remove-book", str(book_id)), (0, ["removed book %d" % book_id]))
        self.assertNotIn(book_id, [b.id for b in models.BOOKS])

    def test_remove_book_unknown_is_1(self):
        self.assertEqual(run_cli("remove-book", "99"), (1, ["no such book"]))

    def test_remove_book_lent_is_1_and_keeps_it(self):
        book_id = new_book()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": new_member()})
        self.assertEqual(run_cli("remove-book", str(book_id)), (1, ["the book is out"]))
        self.assertIn(book_id, [b.id for b in models.BOOKS])

    def test_rename_book_joins_the_title_words(self):
        book_id = new_book("Old")
        code, lines = run_cli("rename-book", str(book_id), "A", "New", "Title")
        self.assertEqual((code, lines), (0, ["renamed book %d" % book_id]))
        self.assertEqual(models.find_book(book_id).title, "A New Title")

    def test_rename_book_unknown_is_1(self):
        self.assertEqual(run_cli("rename-book", "99", "X"), (1, ["no such book"]))

    def test_rename_book_without_a_title_is_1(self):
        book_id = new_book("Keep")
        self.assertEqual(
            run_cli("rename-book", str(book_id)), (1, ["title and author are needed"])
        )
        self.assertEqual(models.find_book(book_id).title, "Keep")

    def test_new_commands_have_help_text(self):
        self.assertTrue(cli.COMMANDS["remove-book"][1])
        self.assertTrue(cli.COMMANDS["rename-book"][1])


if __name__ == "__main__":
    unittest.main()
