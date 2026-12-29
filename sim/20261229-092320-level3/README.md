# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which may be combined:
  `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`,
  `available=yes|no` (not lent / lent), `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a book.
- `GET /authors`: the authors, with the number of books of each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back (the answer has `next_member`, the first in the queue or null).
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only books not lent).
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.

## Tests

    python3 -m unittest discover -s tests -t .
