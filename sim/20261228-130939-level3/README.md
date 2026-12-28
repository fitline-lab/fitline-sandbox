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
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. Optional `on` (YYYY-MM-DD) is the day it is lent, today by default. A loan has `lent`, `due` (LOAN_DAYS after) and `renewals`.
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later (at most MAX_RENEWALS times).
- `GET /loans/overdue`: the loans whose due day is earlier than `?on=DATE` (today by default), earliest due first, each with `days_late`.
- `POST /returns`: take a book back.
- `POST /holds`: wait for a book that is out; answers the place in the queue.
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds/cancel`: give up a hold.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable again.
- `references`: list the reference books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the overdue loans on DATE (YYYY-MM-DD, today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.

## Tests

    python3 -m unittest discover -s tests -t .
