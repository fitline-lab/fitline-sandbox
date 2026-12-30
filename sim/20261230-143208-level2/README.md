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
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /loans/renew`: renew a loan (`{"book_id"}`), `LOAN_DAYS` more days, at most `MAX_RENEWALS` times.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default), each with `days_late`.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, printing its new due day.

## Tests

    python3 -m unittest discover -s tests -t .
