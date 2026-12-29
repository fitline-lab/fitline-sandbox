# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which may be combined:
  `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`,
  `available=yes|no` (not lent / lent), `tag=WORD` (only books with that tag, ignoring case),
  `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book, with optional `"tags"` (a list of words).
- `GET /tags`: each tag in use and the number of books with it.
- `GET /authors`: the authors, with the number of books of each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only books not lent), `--tag WORD` (only books with that tag).
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `tags`: list the tags and how many books have each.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book. `--isbn` sets its ISBN; each `--tag WORD` adds a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
