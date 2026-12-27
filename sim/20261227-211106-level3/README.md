# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, with optional `isbn` and `tags` (a list of words).
- `GET /books?tag=WORD`: the books with that tag.
- `GET /books?reference=yes|no`: only the reference books, or only the others.
- `GET /tags`: the tags in use, with how many books have each.
- `POST /books/reference`: mark or unmark a book as reference-only.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (an optional `on` date, default today; due 14 days later).
- `POST /loans/renew`: renew a loan, moving its due day 14 days later (at most 2 times).
- `GET /loans/overdue`: the loans past their due day, `?on=DATE` (default today).
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--tag WORD]`: list the books, or only those with the tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags in use and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the overdue loans (DATE is `YYYY-MM-DD`, default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `suspend ID`: suspend a member, who then cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.

## Tests

    python3 -m unittest discover -s tests -t .
