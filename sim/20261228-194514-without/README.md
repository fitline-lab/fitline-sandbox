# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book.
- `GET /authors`: the authors, with their number of books.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members (`?suspended=yes` gives only the suspended ones).
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?email=ADDRESS`: find a member by email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the overdue loans, `?on=DATE` (today by default).
- `POST /returns`: take a book back (the answer has `next_member`, the first in the queue or null).
- `GET /holds?book_id=N`: the queue of holds on a book, the next first.
- `POST /holds`: put a member on hold for a book that is out or has a queue (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: take a member's hold off a book (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent).
- `search WORDS...`: list the books whose title or author contains the words.
- `authors`: list the authors with their number of books.
- `members`: list the members.
- `suspended`: list the suspended members.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `overdue [DATE]`: list the loans whose due day is before DATE (today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `holds BOOK_ID`: list the holds on a book, the next first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.

## Tests

    python3 -m unittest discover -s tests -t .
