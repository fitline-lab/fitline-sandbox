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
- `POST /members/email`: set a member's email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /members?suspended=yes`: only the suspended members.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books, the highest first.
- `GET /books?min_rating=N`: only the books rated N or more (N from 1 to 5).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `top`: list the best rated books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
