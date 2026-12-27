# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `tag=WORD` (only the books with that tag), `reference=yes|no`.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id", ...}`).
- `POST /books/remove`: remove a book (`{"id"}`). A lent book cannot be removed.
- `GET /books/removed`: the removed books, the latest removed first (the last KEEP_REMOVED only).
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: make a book reference-only (`{"id", "reference"}`), or lendable again with `"reference": false`.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members (`?suspended=yes` for the suspended ones only).
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, the day lent, `YYYY-MM-DD`).
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /returns`: take a book back.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list each tag in use with the number of books that have it.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. Takes any number of `--tag WORD` options.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: remove a book. A lent book cannot be removed.
- `rename-book ID TITLE...`: change a book's title.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `overdue [DATE]`: list the loans past their due day, on DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day LOAN_DAYS later.
- `references`: list the reference books.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a reference book lendable.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
