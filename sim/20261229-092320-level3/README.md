# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which may be combined:
  `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`,
  `available=yes|no` (not lent / lent), `tag=WORD` (only books with that tag, ignoring case),
  `per_page=N` (1 to 50), `page=N`, `min_rating=N` (only the books rated N or more).
- `POST /books`: add a book, with optional `"tags"` (a list of words).
- `POST /books/rate`: rate a book with `{"id", "stars"}`.
- `GET /books/top`: the best rated books.
- `GET /tags`: each tag in use and the number of books with it.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a book.
- `POST /books/update`: change a book's `"title"`, `"author"` and/or `"tags"` (`{"id", ...}`).
- `POST /books/remove`: remove a book (`{"id"}`); a book that is out cannot be removed.
- `GET /books/removed`: the removed books, the latest removed first.
- `GET /authors`: the authors, with the number of books of each.
- `GET /log`: the log, newest first. `kind=books|members|loans` keeps only that kind.
- `POST /log/clear`: empty the log; answers the number of entries cleared.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts the suspension).
- `GET /fines`: the members who owe money, the most first, as `member_id`, `name`, `owes` (cents). `POST /returns` takes `on` (the day of the return, YYYY-MM-DD, default today) and answers `fine`, the cents owed for a late return.
- `POST /payments`: take money off a member's debt (`{"member_id", "amount"}`, amount in cents).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on`: the day lent, YYYY-MM-DD, default today).
- `POST /loans/renew`: renew a loan for `LOAN_DAYS` more days (`MAX_RENEWALS` times at most).
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, default today), with `days_late`.
- `POST /returns`: take a book back.
- `GET /history`: list loan history.
- `GET /stats`: show loan statistics.
- `POST /returns`: take a book back (the answer has `next_member`, the first in the queue or null).
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only books not lent), `--tag WORD` (only books with that tag).
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `remove-book ID`: remove a book from the shelf (not while it is out).
- `rename-book ID TITLE...`: change a book's title.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `tags`: list the tags and how many books have each.
- `rate BOOK_ID STARS`: rate a book.
- `top`: list the top rated books.
- `members`: list the members.
- `loans`: list the books that are out.
- `log [books|members|loans]`: show the log, newest first.
- `clear-log`: empty the log.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book. `--isbn` sets its ISBN; each `--tag WORD` adds a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans past their due day (DATE is YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan; prints the new due day.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fine (amount in cents).
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `history MEMBER_ID`: list a member's loan history.
- `stats`: show library statistics.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.

## Tests

    python3 -m unittest discover -s tests -t .
