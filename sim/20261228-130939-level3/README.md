# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. Optional `on` (YYYY-MM-DD) is the day it is lent, today by default. A loan has `lent`, `due` (LOAN_DAYS after) and `renewals`.
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later (at most MAX_RENEWALS times).
- `GET /loans/overdue`: the loans whose due day is earlier than `?on=DATE` (today by default), earliest due first, each with `days_late`.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the overdue loans on DATE (YYYY-MM-DD, today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.

## Tests

    python3 -m unittest discover -s tests -t .
