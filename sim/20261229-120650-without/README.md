# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or
  author contains TEXT), `sort=title|author`, `available=yes|no`,
  `per_page=N` (1 to 50), `page=N`. Each book has `available`.
- `GET /authors`: the authors, each with its number of books.
- `POST /books`: add a book, optionally with an ISBN.
- `POST /books/update`: change a book's `title`, `author` or `tags` by its `id`.
- `POST /books/remove`: remove a book by its `id` (not while it is out).
- `GET /books/removed`: the removed books, latest first (the last 10 are kept).
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `GET /tags`: the tags in use, each with the number of books that have it.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, the day lent, YYYY-MM-DD; today by default).
- `GET /loans/overdue?on=DATE`: the loans due before DATE (default today), with `days_late`.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `POST /returns`: take a book back (optional `on`, the day returned, YYYY-MM-DD; today by default), optionally recording damage. The answer has `fine`, the cents owed for a late return.
- `GET /fines`: the members who owe fines, the most first.
- `POST /payments`: pay part of a member's fines, `member_id` and a whole-number `amount` in cents.
- `GET /history`: the loans made, latest first, with `lent` and `returned` (null while out); filter by `member_id=N` or `book_id=N`; at most `config.HISTORY_LIMIT`.
- `GET /stats`: the numbers of books, members, loans out and returns, and the most lent books (`popular`).
- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a book.
- `GET /log`: the library log, newest first; `?kind=books`, `?kind=members` or `?kind=loans` gives one kind.
- `POST /log/clear`: empty the log.
- `GET /holds?book_id=NUMBER`: the queue of holds on a book.
- `POST /holds`: wait for a book that is out (or has a queue).
- `POST /holds/cancel`: give up a hold.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--sort title|author] [--available] [--tag WORD]`: list the books.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `tags`: list the tags, each with the number of books that have it.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: remove a book (not while it is out).
- `rename-book ID TITLE...`: change a book's title.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `overdue [DATE]`: list the loans overdue on DATE (default today).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `log [books|members|loans]`: show the log, newest first, or only one kind.
- `clear-log`: empty the log.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `fines`: list the members who owe fines, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines (AMOUNT in cents).
- `history MEMBER_ID`: list a member's loans, latest first, with the day returned or still out.
- `stats`: count the books, members, loans and returns.

## Tests

    python3 -m unittest discover -s tests -t .
