# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50, default `PAGE_SIZE`), `tag=WORD` (only the books with that tag, ignoring case). Each book has `available`, `tags` and `isbn`.
- `GET /authors`: the authors, by name ignoring case, with their number of books.
- `GET /log`: the log, newest first, `[{"number", "what"}]`. `kind=books|members|loans` gives only that kind (loans: lent and came back). Only the newest `LOG_LIMIT` entries are kept.
- `POST /log/clear`: empty the log, answering `{"cleared": N}`. Numbers go on.
- `POST /books`: add a book, with an optional `"tags"` list of words.
- `GET /tags`: the tags in use, with the number of books that have each, most used first.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/suspend`: suspend a member, `{"id", "suspended"}`; `"suspended": false` ends the suspension.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, YYYY-MM-DD, default today).
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, default today).
- `POST /returns`: take a book back.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books (`config.TOP_COUNT` of them).
- `GET /books?min_rating=N`: only the books rated N stars or more.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only books not lent), `--tag WORD` (only books with that tag). A lent book has ` (out)` after its author; the tags, if any, come last in square brackets.
- `search WORDS...`: find books whose title or author contains the words, or print `no books found`.
- `authors`: list the authors with their number of books.
- `log [books|members|loans]`: list the log, newest first, as `NUMBER  WHAT`, optionally only one kind.
- `clear-log`: empty the log.
- `members`: list the members.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `loans`: list the books that are out.
- `overdue [DATE]`: list the overdue loans (DATE is YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `tags`: list the tags with the number of books that have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
