# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book. An optional `"tags"` list gives its tags.
- `GET /tags`: the tags in use, with the number of books that have each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member with `{"id", "suspended"}`; `suspended` is true by default, `false` ends the suspension.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /returns` also takes `on` (the day returned, today by default); a late return answers a `fine`, which the member owes.
- `POST /payments`: take `amount` cents off what a member owes, with `{"member_id", "amount"}`.
- `GET /fines`: the members who owe money, the most first.
- `GET /authors`: the authors, with the number of books of each.
- `POST /returns`: take a book back.
- `GET /holds?book_id=N`: the queue of holds on a book, `{"book_id", "member_id", "position"}`, 1 is next.
- `POST /holds`: wait for a book that is out, `{"book_id", "member_id"}`; the answer is the hold with its `position`.
- `POST /holds/cancel`: give up a hold, `{"book_id", "member_id"}`.
- `POST /books/rate`: rate a book from 1 to 5 stars, with `{"id", "stars"}`.
- `GET /books/top`: the best rated books.
- `GET /books?min_rating=N`: only the books rated N stars or more.
- `GET /history`: the loans made, latest first, at most `HISTORY_LIMIT`; `?member_id=N` and `?book_id=N` filter. `returned` is null while the book is out.
- `GET /stats`: the numbers of books, members, books out and returns, and `popular`: the `POPULAR_COUNT` books lent most often.
- `GET /log`: the log, newest first; `?kind=books|members|loans` for one kind.
- `POST /log/clear`: empty the log; answers `{"cleared": n}`.
- `POST /books/reference`: make a book a reference book or make it lendable.
- `POST /books/update`: change a book's `title`, `author` or `tags` with `{"id"}` and any of them.
- `POST /books/remove`: remove a book with `{"id"}`; a lent book cannot be removed.
- `GET /books/removed`: the removed books, the latest removed first (the last `KEEP_REMOVED` are kept).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books, with `--sort title|author`, `--available` and `--tag WORD`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `members`: list the members.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `loans`: list the books that are out.
- `overdue [DATE]`: list the overdue loans (DATE is today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `history MEMBER_ID`: list the loans of a member, latest first.
- `stats`: show the numbers of books, members, loans and returns.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: take money off what a member owes.
- `tags`: list the tags with the number of books that have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `holds BOOK_ID`: list the holds on a book.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `log [books|members|loans]`: show the log, newest first.
- `clear-log`: empty the log.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable again.
- `references`: list the reference books.
- `remove-book ID`: remove a book from the library; a lent book stays.
- `rename-book ID TITLE...`: change the title of a book.

## Tests

    python3 -m unittest discover -s tests -t .
