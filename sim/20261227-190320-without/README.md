# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains it),
  `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book, optionally with an ISBN.
- `GET /authors`: each author with the number of books.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members. `?suspended=yes` gives only suspended members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default).
- `POST /returns`: take a book back.
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: pay toward what a member owes (`member_id`, `amount` in cents).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only the books not lent).
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay toward a member's fine (amount in cents).

## Tests

    python3 -m unittest discover -s tests -t .
