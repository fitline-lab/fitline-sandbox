# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book. `tags` is an optional list of words.
- `GET /tags`: the tags in use, with how many books have each.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. An optional `on` (YYYY-MM-DD) is the day it is lent, today by default.
- `POST /returns`: take a book back.
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day, with `days_late`. An optional `on` (YYYY-MM-DD) is the day to check, today by default.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags and how many books have each.
- `books [--tag WORD]`: list the books, or only those with a tag.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an ISBN and tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans past their due day, on DATE (YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, moving its due day `LOAN_DAYS` later.

## Tests

    python3 -m unittest discover -s tests -t .
