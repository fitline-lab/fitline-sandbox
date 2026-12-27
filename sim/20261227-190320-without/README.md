# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, optionally with an ISBN.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members. `?suspended=yes` gives only the suspended ones.
- `POST /members`: add a member.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` is true by default, false ends the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default).
- `POST /returns`: take a book back.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`); the answer gives the place in the queue (1 is next).
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `holds BOOK_ID`: list the holds on a book, the oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on the hold queue of a book.

## Tests

    python3 -m unittest discover -s tests -t .
