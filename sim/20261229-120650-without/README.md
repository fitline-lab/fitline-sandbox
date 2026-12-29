# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book, optionally with an ISBN.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `GET /tags`: the tags in use, each with the number of books that have it.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, the day lent, YYYY-MM-DD; today by default).
- `GET /loans/overdue?on=DATE`: the loans due before DATE (default today), with `days_late`.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--tag WORD]`: list the books, or only those with the tag.
- `tags`: list the tags, each with the number of books that have it.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans overdue on DATE (default today).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
