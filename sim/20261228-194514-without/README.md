# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the overdue loans, `?on=DATE` (today by default).
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `top`: list the best rated books.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans whose due day is before DATE (today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.

## Tests

    python3 -m unittest discover -s tests -t .
