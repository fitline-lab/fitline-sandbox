# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `tag=WORD` (only the books with that tag), `per_page=N` (1 to 50), `page=N`.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `GET /tags`: the tags in use, with the number of books that have each one.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id", ...}`, the same rules as `POST /books`).
- `POST /books/remove`: remove a book (`{"id"}`); a book that is out cannot be removed. Ids are never given again.
- `GET /books/removed`: the removed books, the latest removed first (the last 10 are kept).
- `GET /books/top`: the best rated books.
- `GET /authors`: the authors, with their number of books.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members (`?suspended=yes` gives only the suspended ones).
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?email=ADDRESS`: find a member by email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts the suspension).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the overdue loans, `?on=DATE` (today by default).
- `POST /returns`: take a book back.
- `GET /log`: show the newest library log entries, optionally filtered by kind.
- `POST /log/clear`: clear the library log.
- `POST /returns`: take a book back (`on` is the day returned, today by default; the answer has the `fine`, which the member owes).
- `POST /returns`: take a book back (`on` is the day returned, today by default; the answer has the `fine`, which the member owes, and `next_member`, the first in the queue or null).
- `GET /history`: the loans made, the latest first (`?member_id=N`, `?book_id=N` filter; at most `config.HISTORY_LIMIT`).
- `GET /stats`: the numbers of books, members, books out and returns, and the most often lent books (`popular`).
- `GET /holds?book_id=N`: the queue of holds on a book, the next first.
- `POST /holds`: put a member on hold for a book that is out or has a queue (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: take a member's hold off a book (`{"book_id", "member_id"}`).
- `POST /payments`: pay part of a member's debt, `{"member_id", "amount"}` in cents.
- `GET /fines`: the members who owe money, the most first.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--tag WORD` (only the books with that tag), `--sort title|author`, `--available` (only the books not lent).
- `search WORDS...`: list the books whose title or author contains the words.
- `authors`: list the authors with their number of books.
- `members`: list the members.
- `suspended`: list the suspended members.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `loans`: list the books that are out.
- `tags`: list the tags with the number of books that have each one.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `top`: list the best rated books.
- `remove-book ID`: remove a book from the shelf (a book that is out cannot be removed).
- `rename-book ID TITLE...`: change the title of a book.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `overdue [DATE]`: list the loans whose due day is before DATE (today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `log [KIND]`: show the library log, optionally filtered by kind.
- `clear-log`: clear the library log.
- `history MEMBER_ID`: list the loans of a member, latest first, with the day returned or `still out`.
- `stats`: print the numbers of books, members, loans and returns.
- `holds BOOK_ID`: list the holds on a book, the next first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's debt, in cents, and print what is left.

## Tests

    python3 -m unittest discover -s tests -t .
