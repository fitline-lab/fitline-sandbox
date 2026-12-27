# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

<<<<<<< HEAD
- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50).
- `POST /books`: add a book.
- `GET /authors`: each author with the number of books.
=======
- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `tag=WORD` (only the books with that tag), `reference=yes|no`.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: make a book reference-only (`{"id", "reference"}`), or lendable again with `"reference": false`.
>>>>>>> origin/fitline-sim/20261227-195555-level2/T01-book-tags
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, the day lent, `YYYY-MM-DD`).
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /returns`: take a book back, optionally recording damage.
- `POST /books/repair`: repair a damaged book.
- `GET /books/damaged`: list damaged books.

## Commands

Run `python3 -m shelf.cli <command>`.

<<<<<<< HEAD
- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent).
=======
- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
>>>>>>> origin/fitline-sim/20261227-195555-level2/T01-book-tags
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans past their due day, on DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day LOAN_DAYS later.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `email MEMBER_ID ADDRESS`: set a member email address.

## Tests

    python3 -m unittest discover -s tests -t .
