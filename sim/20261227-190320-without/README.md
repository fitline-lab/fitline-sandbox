# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains it),
  `sort=title|author`, `available=yes|no`, `tag=WORD` (only the books with that tag), `per_page=N` (1 to 50), `page=N`.
- `GET /books/damaged`: the damaged books.
- `POST /books/repair`: repair a damaged book.
- `POST /books`: add a book, optionally with an ISBN and an optional `"tags"` list.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id", ...}`).
- `POST /books/remove`: remove a book that is not out (`{"id"}`).
- `GET /books/removed`: the removed books, the latest removed first.
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /authors`: each author with the number of books.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members. `?suspended=yes` gives only suspended members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default).
- `POST /returns`: take a book back.
- `GET /log`: show the library log, optionally filtered by kind.
- `POST /log/clear`: clear the library log.
- `POST /returns`: take a book back. `on=DATE` is the day of the return (today by default).
- `GET /history`: the loans made, the latest first, at most `HISTORY_LIMIT`. Query: `member_id=N`, `book_id=N`.
- `GET /stats`: the numbers of books, members, loans out now and returns, and the `POPULAR_COUNT` most lent books.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`); the answer gives the place in the queue (1 is next).
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books (`config.TOP_COUNT` of them).
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: pay toward what a member owes (`member_id`, `amount` in cents).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
- `tags`: list the tags and how many books have each.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `log [books|members|loans]`: show the library log.
- `clear-log`: clear the library log.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `remove-book ID`: remove a book that is not out.
- `rename-book ID TITLE...`: change a book's title.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `history MEMBER_ID`: the loans of a member, the latest first, with the day each was returned or "still out".
- `stats`: the numbers of books, members, loans out now and returns.
- `holds BOOK_ID`: list the holds on a book, the oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on the hold queue of a book.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay toward a member's fine (amount in cents).

## Tests

    python3 -m unittest discover -s tests -t .
