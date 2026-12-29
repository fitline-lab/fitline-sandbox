# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `GET /books?tag=WORD`: the books with that tag, a page at a time.
- `POST /books`: add a book, optionally with an ISBN and `"tags"` (a list of words).
- `GET /tags`: each tag in use and how many books have it, most used first.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `books --tag WORD`: list the books with that tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
