# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which combine:
  `q=TEXT` (title or author contains TEXT), `sort=title` or `sort=author`,
  `available=yes` or `available=no`, `per_page=N` (1 to 50), `tag=WORD` (only the books with that tag),
  `min_rating=N` (rated N or more).
- `GET /authors`: the authors, with the number of books of each.
- `POST /books`: add a book. `tags` is an optional list of words.
- `GET /tags`: the tags in use, with how many books have each.
- `POST /books/reference`: make a book reference-only or lendable again.
- `POST /books/update`: change a book with `{"id"}` and any of `title`, `author`, `tags`. Answers the book.
- `POST /books/remove`: take a book off the shelf with `{"id"}`. A book that is out cannot be removed (409).
- `GET /books/removed`: the removed books, the latest removed first, at most `KEEP_REMOVED`.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?suspended=yes`: the suspended members.
- `POST /members/suspend`: suspend a member with `{"id"}`, or end the suspension with `{"id", "suspended": false}`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book. An optional `on` (YYYY-MM-DD) is the day it is lent, today by default.
- `POST /returns`: take a book back. An optional `on` (YYYY-MM-DD) is the day it comes back, today by default. The answer has `fine` (cents, `FINE_PER_DAY` per late day, at most `MAX_FINE`), which the member owes.
- `POST /books/rate`: rate a book with `{"id", "stars"}`, a whole number from 1 to 5.
- `GET /books/top`: the best rated books, highest rating first.
- `GET /history`: the loans made, latest first, with `book_id`, `member_id`, `lent` and `returned` (null while out). Query values: `member_id=N`, `book_id=N`. At most `HISTORY_LIMIT` entries.
- `GET /stats`: the numbers of books, members, books out now (`loans`) and returns, and `popular`, the books lent most often.
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day, with `days_late`. An optional `on` (YYYY-MM-DD) is the day to check, today by default.
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: pay part of what a member owes, `{"member_id", "amount"}` in cents.
- `GET /holds?book_id=N`: the queue of holds on a book, the next first.
- `POST /holds`: wait for a book with `{"book_id", "member_id"}`; answers the `position` in the queue (1 is next).
- `POST /holds/cancel`: give up a hold with `{"book_id", "member_id"}`.
- `GET /log`: the log, the newest first. An optional `kind=books|members|loans` keeps only that kind.
- `POST /log/clear`: empty the log; answers how many entries there were as `{"cleared"}`.

## Commands

Run `python3 -m shelf.cli <command>`.

- `reference ID`: keep a book in the library.
- `unreference ID`: make a book lendable again.
- `references`: list the reference books.
- `books`: list the books. Options: `--sort title|author`, `--available`, `--tag WORD`.
- `search WORDS...`: list the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an ISBN and tags.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: take a book off the shelf. A book that is out cannot be removed.
- `rename-book ID TITLE...`: change a book's title.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of what a member owes, AMOUNT in cents.
- `add-member NAME`: add a member.
 - `email MEMBER_ID ADDRESS`: set a member's email address.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the top rated books.
- `suspend ID`: suspend a member so they cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans past their due day, on DATE (YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, moving its due day `LOAN_DAYS` later.
- `history MEMBER_ID`: list a member's loans, latest first, with the day each was lent and returned or still out.
- `stats`: count the books, members, loans (books out now) and returns.
- `holds BOOK_ID`: list the holds on a book, the next first.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.
- `log [books|members|loans]`: show the log, the newest first.
- `clear-log`: empty the log.

## Tests

    python3 -m unittest discover -s tests -t .
