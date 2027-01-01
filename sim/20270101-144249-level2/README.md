# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## Ratings

- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to `MAX_STARS`.
- `GET /books?min_rating=N`: only the books rated N or more.
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `rate BOOK_ID STARS`: rate a book (command line).
- `top`: list the `TOP_COUNT` best rated books (command line).

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default). A member may have `config.MAX_LOANS` books out at most, and a suspended member borrows nothing.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /returns`: take a book back (`on` is the day returned, today by default). A late book costs `config.FINE_PER_DAY` cents a day, at most `config.MAX_FINE`; the answer has the `fine`.
- `POST /payments`: pay part of a member's fines (`{"member_id", "amount"}`, in cents).
- `GET /fines`: the members who owe fines, the most first.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `overdue [DATE]`: list the loans past their due day (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `add-book TITLE AUTHOR`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `fines`: list the members who owe fines, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines (in cents).

## Tests

    python3 -m unittest discover -s tests -t .
