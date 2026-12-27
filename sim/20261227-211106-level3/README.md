# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, combined: `q=TEXT` (title or author contains it, ignoring case), `sort=title|author`, `available=yes|no`, `tag=WORD` (only books with that tag, ignoring case), `min_rating=N` (1 to 5), `reference=yes|no`, `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book, with optional `isbn` and `tags` (a list of words).
- `GET /tags`: the tags in use, with how many books have each.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: mark or unmark a book as reference-only.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (an optional `on` date, default today; due 14 days later).
- `POST /loans/renew`: renew a loan, moving its due day 14 days later (at most 2 times).
- `GET /loans/overdue`: the loans past their due day, `?on=DATE` (default today).
- `POST /returns`: take a book back (an optional `on` date, default today).
- `GET /history`: the loans made, latest first, `?member_id=N` and `?book_id=N` to filter, at most 50 (`returned` is null while the book is out).
- `GET /stats`: the numbers of books, members, loans out and returns, and the most often lent books (`popular`).
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only books not lent), `--tag WORD` (only books with that tag).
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
- `overdue [DATE]`: list the overdue loans (DATE is `YYYY-MM-DD`, default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `suspend ID`: suspend a member, who then cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.
- `history MEMBER_ID`: list the loans of a member, latest first, each with its return day or `still out`.
- `stats`: print the numbers of books, members, loans and returns.

## Tests

    python3 -m unittest discover -s tests -t .
