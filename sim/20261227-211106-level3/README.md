# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, combined: `q=TEXT` (title or author contains it, ignoring case), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50).
- `POST /books`: add a book, with optional `isbn` and `tags` (a list of words).
- `GET /books?tag=WORD`: the books with that tag.
- `GET /books?reference=yes|no`: only the reference books, or only the others.
- `GET /tags`: the tags in use, with how many books have each.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: mark or unmark a book as reference-only.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (an optional `on` date, default today; due 14 days later).
- `POST /loans/renew`: renew a loan, moving its due day 14 days later (at most 2 times).
- `GET /loans/overdue`: the loans past their due day, `?on=DATE` (default today).
- `POST /returns`: take a book back (an optional `on` date, default today); a late return adds a fine to the member's `owes` (cents).
- `GET /fines`: the members who owe more than 0, the most first.
- `POST /payments`: pay part of a member's fines (`{"member_id", "amount"}`, amount in cents).
- `GET /log`: show the library log, optionally filtered by kind.
- `POST /log/clear`: clear the library log.
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--tag WORD] [--sort title|author] [--available]`: list the books, optionally only those with the tag, sorted, or only those not lent.
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `rate BOOK_ID STARS`: rate a book with stars from 1 to 5.
- `top`: list the best rated books.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags in use and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member, who then cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the overdue loans (DATE is `YYYY-MM-DD`, default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `fines`: list the members who owe fines, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines (AMOUNT in cents), printing what is left.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.

## Tests

    python3 -m unittest discover -s tests -t .

Log commands:

- `log [KIND]`: show the library log.
- `clear-log`: clear the library log.
