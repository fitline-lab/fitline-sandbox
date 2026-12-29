# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?min_rating=N` keeps the books rated N or more.
- `POST /books`: add a book.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /books/rate`: rate a book with `{"id", "stars"}`, a whole number from 1 to 5.
- `GET /books/top`: the best rated books, highest rating first.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the top rated books.

## Tests

    python3 -m unittest discover -s tests -t .
