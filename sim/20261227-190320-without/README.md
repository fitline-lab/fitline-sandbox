# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book, optionally with an ISBN and an optional `"tags"` list.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default).
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `tags`: list the tags and how many books have each.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.

## Tests

    python3 -m unittest discover -s tests -t .
