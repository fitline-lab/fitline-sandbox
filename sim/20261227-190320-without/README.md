# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains it),
  `sort=title|author`, `available=yes|no`, `tag=WORD` (only the books with that tag), `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book, optionally with an ISBN and an optional `"tags"` list.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /authors`: each author with the number of books.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members. `?suspended=yes` gives only the suspended ones.
- `POST /members`: add a member.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` is true by default, false ends the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default).
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
- `tags`: list the tags and how many books have each.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.

## Tests

    python3 -m unittest discover -s tests -t .
