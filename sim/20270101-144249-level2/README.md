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
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. A member may have `config.MAX_LOANS` books out at most, and a suspended member borrows nothing.
- `POST /returns`: take a book back.
- `GET /log`: the log entries, newest first. `?kind=books`, `?kind=members` or `?kind=loans` gives only that kind.
- `POST /log/clear`: empty the log; answers how many entries there were.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `log [KIND]`: show the log, newest first; KIND is `books`, `members` or `loans`.
- `clear-log`: empty the log.

## Tests

    python3 -m unittest discover -s tests -t .
