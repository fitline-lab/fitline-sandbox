# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values, which combine:
  `q=TEXT` (title or author contains TEXT), `sort=title|author`,
  `available=yes|no`, `per_page=N` (1 to 50), `page=N`, `reference=yes|no`,
  `tag=WORD`, `min_rating=N` (only the books rated N or more). Paging counts
  only the books left after the filters.
- `GET /authors`: the authors and their book counts.
- `GET /books/damaged`: the damaged books.
- `POST /books`: add a book, with an optional `"tags"` list of words.
- `GET /books?tag=WORD`: the books with that tag, ignoring case.
- `GET /tags`: the tags in use, each with the number of books that have it.
- `POST /books/reference`: make a book a reference book or make it lendable.
- `POST /books/repair`: repair a damaged book.
- `GET /isbn`: find a book by ISBN.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id"}` and any of them).
- `POST /books/remove`: remove a book (`{"id"}`); a lent book stays. Its id is never given again.
- `GET /books/removed`: the removed books, the latest removed first (the latest `config.KEEP_REMOVED` are kept).
- `GET /books/top`: the best rated books.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` is true by default, false ends the suspension).
- `GET /fines`: the members who owe money, the most first. A late return (`POST /returns` with `on`, the day returned) adds its fine to the member's `owes`.
- `POST /payments`: take money off what a member owes (`{"member_id", "amount"}`, in cents).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, default today).
- `POST /loans/renew`: renew a loan, moving its due day on.
- `GET /loans/overdue`: the loans past due on a day (`?on=DATE`, default today).
- `POST /returns`: take a book back (`on` is the day returned, default today).
- `GET /history`: the loans made, latest first (`?member_id=N` and `?book_id=N` filter; at most `config.HISTORY_LIMIT`).
- `GET /stats`: the numbers of books, members, loans out now and returns, and the most lent books.
- `GET /log`: show the library log, optionally filtered by kind.
- `POST /log/clear`: clear the library log.
- `GET /holds?book_id=N`: the queue of holds on a book.
- `POST /holds`: put a hold on a book that is out.
- `POST /holds/cancel`: cancel a hold.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author` sorts them, `--available`
  lists only the books that are not lent, `--tag WORD` lists only the books
  with that tag. A lent book ends with ` (out)`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their book counts.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags, each with the number of books that have it.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. `--tag WORD` (repeatable) gives it a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `remove-book ID`: remove a book from the library (a lent book stays).
- `rename-book ID TITLE...`: change the title of a book.
- `top`: list the best rated books.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `log [KIND]`: show the library log.
- `clear-log`: clear the library log.
- `holds BOOK_ID`: list the holds on a book.
- `hold BOOK_ID MEMBER_ID`: put a hold on a book.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: take money off what a member owes.
- `overdue [DATE]`: list the loans past due on DATE (default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `history MEMBER_ID`: list the loans of a member, latest first.
- `stats`: print the numbers of books, members, loans and returns.

## Tests

    python3 -m unittest discover -s tests -t .
