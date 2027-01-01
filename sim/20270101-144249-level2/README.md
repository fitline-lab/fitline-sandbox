# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## Ratings

- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to `MAX_STARS`.
- `GET /books?min_rating=N`: only the books rated N or more.
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `rate BOOK_ID STARS`: rate a book (command line).
- `top`: list the `TOP_COUNT` best rated books (command line).

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
