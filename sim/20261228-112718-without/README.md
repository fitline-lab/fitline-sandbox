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
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `POST /holds`: wait for a book that is out (or already waited for).
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds/cancel`: cancel a member's hold on a book.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: end a member's suspension.
- `suspended`: list the suspended members.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on the hold queue for a book.

## Tests

    python3 -m unittest discover -s tests -t .
