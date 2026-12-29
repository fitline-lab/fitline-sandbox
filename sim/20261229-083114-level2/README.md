# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /books`: the books, a page at a time. Query values: `q` (text in the title or author), `sort` (`title` or `author`), `available` (`yes` or `no`), `per_page` (1 to 50).
- `GET /books`: the books, a page at a time. Query values: `q` (text in the title or author), `sort` (`title` or `author`), `available` (`yes` or `no`), `per_page` (1 to 50), `tag` (only the books with that tag).
- `POST /books`: add a book, optionally with an ISBN and `"tags"` (a list of words).
- `GET /tags`: each tag in use and how many books have it, most used first.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /payments`: take money off a member's fine, `{"member_id", "amount"}` with amount in cents.
- `GET /fines`: the members who owe money, the most first.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, YYYY-MM-DD, the day lent; today by default).
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to `MAX_STARS`.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id"}` and any of them).
- `POST /books/remove`: remove a book that is not out (`{"id"}`); it keeps its id, which is never given again.
- `GET /books/removed`: the removed books, the latest removed first (the latest `KEEP_REMOVED` only).
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `POST /returns`: take a book back (optional `on`, YYYY-MM-DD, the day returned; today by default), optionally recording damage; the answer has `fine`, the late fine in cents, and `next_member`, the first in the queue on hold, or null.
- `GET /history`: the loans made, latest first, at most `HISTORY_LIMIT` (`?member_id=N` and `?book_id=N` filter).
- `GET /stats`: the numbers of books, members, books out now and returns, and the `POPULAR_COUNT` most lent books.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a book.
- `GET /authors`: the authors and their number of books.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /members?suspended=yes`: only the suspended members.
- `GET /log`: the log, newest first. `?kind=books`, `?kind=members` or `?kind=loans` gives only that kind.
- `POST /log/clear`: empty the log; answers `{"cleared": N}`.
- `GET /holds?book_id=NUMBER`: the queue of holds on a book, the oldest first.
- `POST /holds`: put a member on hold for a book that is out (`{"book_id", "member_id"}`); answers the position (1 is next).
- `POST /holds/cancel`: cancel a hold (`{"book_id", "member_id"}`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--sort title|author] [--available] [--tag WORD]`: list the books.
- `search WORDS...`: list the books whose title or author has the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `overdue [DATE]`: list the loans past their due day, for DATE (YYYY-MM-DD, today by default).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `rate BOOK_ID STARS`: rate a book, from 1 to `MAX_STARS` stars.
- `top`: list the best rated books.
- `loans`: list the books that are out.
- `tags`: list the tags and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME [--email ADDRESS]`: add a member.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: take AMOUNT cents off a member's fine, printing what is left.
- `suspend ID`: suspend a member so they cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `history MEMBER_ID`: list the loans of a member, latest first, with the day returned or `still out`.
- `stats`: count the books, members, loans (books out now) and returns.
- `log [KIND]`: show the log, newest first; `KIND` is `books`, `members` or `loans`.
- `clear-log`: empty the log.
- `holds BOOK_ID`: list the holds on a book, in queue order.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `remove-book BOOK_ID`: remove a book that is not out.
- `rename-book BOOK_ID TITLE...`: change the title of a book.

## Tests

    python3 -m unittest discover -s tests -t .
