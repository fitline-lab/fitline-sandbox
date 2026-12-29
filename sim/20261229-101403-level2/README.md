# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: the suspended members.
- `POST /members/suspend`: suspend a member with `{"id"}`, or end the suspension with `{"id", "suspended": false}`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. An optional `on` (YYYY-MM-DD) is the day it is lent, today by default.
- `POST /returns`: take a book back. An optional `on` (YYYY-MM-DD) is the day it comes back, today by default. The answer has `fine` (cents, `FINE_PER_DAY` per late day, at most `MAX_FINE`), which the member owes.
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day, with `days_late`. An optional `on` (YYYY-MM-DD) is the day to check, today by default.
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: pay part of what a member owes, `{"member_id", "amount"}` in cents.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of what a member owes, AMOUNT in cents.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member so they cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans past their due day, on DATE (YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, moving its due day `LOAN_DAYS` later.

## Tests

    python3 -m unittest discover -s tests -t .
