# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `GET /tags`: the tags in use, with the number of books that have each one.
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

- `books [--tag WORD]`: list the books, or only those with a tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags with the number of books that have each one.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans whose due day is before DATE (today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.

## Tests

    python3 -m unittest discover -s tests -t .
