# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `POST /books/reference`: make a book reference-only or lendable again.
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
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `reference ID`: keep a book in the library.
- `unreference ID`: make a book lendable again.
- `references`: list the reference books.
- `overdue [DATE]`: list the loans past their due day, on DATE (YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, moving its due day `LOAN_DAYS` later.

## Tests

    python3 -m unittest discover -s tests -t .
