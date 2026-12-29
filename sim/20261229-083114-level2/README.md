# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /books`: the books, a page at a time. Query values: `q` (text in the title or author), `sort` (`title` or `author`), `available` (`yes` or `no`), `per_page` (1 to 50).
- `POST /books`: add a book, optionally with an ISBN.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, YYYY-MM-DD, the day lent; today by default).
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to `MAX_STARS`.
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `POST /returns`: take a book back.
- `GET /authors`: the authors and their number of books.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /members?suspended=yes`: only the suspended members.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--sort title|author] [--available]`: list the books.
- `search WORDS...`: list the books whose title or author has the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `overdue [DATE]`: list the loans past their due day, for DATE (YYYY-MM-DD, today by default).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `rate BOOK_ID STARS`: rate a book, from 1 to `MAX_STARS` stars.
- `top`: list the best rated books.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member so they cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
