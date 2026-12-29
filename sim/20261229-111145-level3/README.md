# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member with `{"id", "suspended"}`; `suspended` is true by default, `false` ends the suspension.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /holds?book_id=N`: the queue of holds on a book, `{"book_id", "member_id", "position"}`, 1 is next.
- `POST /holds`: wait for a book that is out, `{"book_id", "member_id"}`; the answer is the hold with its `position`.
- `POST /holds/cancel`: give up a hold, `{"book_id", "member_id"}`.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `holds BOOK_ID`: list the holds on a book.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.

## Tests

    python3 -m unittest discover -s tests -t .
