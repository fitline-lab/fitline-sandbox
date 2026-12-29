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
- `POST /loans`: lend a book (`on`: the day lent, YYYY-MM-DD, default today).
- `POST /loans/renew`: renew a loan for `LOAN_DAYS` more days (`MAX_RENEWALS` times at most).
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, default today), with `days_late`.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans past their due day (DATE is YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan; prints the new due day.

## Tests

    python3 -m unittest discover -s tests -t .
