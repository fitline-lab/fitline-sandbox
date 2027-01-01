# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book. An optional `"tags"` list gives it tags, and an optional `"isbn"` gives it an ISBN.
- `GET /tags`: the tags in use, with how many books have each.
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
- `GET /log`: the log, newest first. `?kind=books`, `?kind=members` or `?kind=loans` gives only that kind.
- `POST /log/clear`: empty the log.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `top`: list the best rated books.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags, with how many books have each.
- `add-book TITLE AUTHOR [--tag WORD ...] [--isbn NUMBER]`: add a book. Each `--tag WORD` adds a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `log [KIND]`: show the log, newest first; KIND is `books`, `members` or `loans`.
- `clear-log`: empty the log.

## Tests

    python3 -m unittest discover -s tests -t .
