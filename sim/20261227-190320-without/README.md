# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book. An optional `"tags"` list gives it tags.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `books --tag WORD` lists only the books with that tag.
- `tags`: list the tags and how many books have each.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--tag WORD]...`: add a book, with any number of tags.
- `add-member NAME`: add a member.

## Tests

    python3 -m unittest discover -s tests -t .
