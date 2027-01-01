# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend or unsuspend a member.
- `POST /members/email`: set a member's email address.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book, subject to the member loan limit and suspension (`on` is the day lent).
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: list loans past their due day.
- `POST /returns`: take a book back.
- `POST /books/reference`: mark or unmark a book as reference-only.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `overdue [DATE]`: list overdue loans.
- `renew BOOK_ID`: renew a loan.
- `add-book TITLE AUTHOR`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `references`: list the reference books.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.

## Tests

    python3 -m unittest discover -s tests -t .
