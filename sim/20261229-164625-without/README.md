# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /authors`: the authors; `GET /books` takes `q`, `sort`, `available` and `per_page`.
- `POST /members/suspend`: suspend a member, or end it; `GET /members?suspended=yes`.
- `GET /tags`: the tags and how many books have each; `GET /books?tag=` filters.
- `GET /loans/overdue`: the late loans.
- `POST /loans/renew`: give a loan more time.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `search WORDS`: find books.
- `authors`: list the authors.
- `suspend ID`, `unsuspend ID`: stop and allow borrowing.
- `suspended`: list the suspended members.
- `tags`: list the tags.
- `overdue [DATE]`: list the late loans.
- `renew BOOK_ID`: give a loan more time.

## Tests

    python3 -m unittest discover -s tests -t .
