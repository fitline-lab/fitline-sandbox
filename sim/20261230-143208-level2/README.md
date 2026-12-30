# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q` (search title and author), `sort` (`title` or `author`), `available` (`yes` or `no`), `per_page` (1 to 50), `page`.
- `POST /books`: add a book.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a damaged book.
- `GET /books`: the books, a page at a time. Query values: `q` (search title and author), `sort` (`title` or `author`), `available` (`yes` or `no`), `tag` (only the books with this tag), `per_page` (1 to 50), `page`.
- `POST /books`: add a book, with an optional `"tags"` list.
- `GET /tags`: the tags in use, with how many books have each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member (`suspended` false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /authors`: the authors, with their number of books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent).
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with this tag).
- `tags`: list the tags and how many books have each.
- `members`: list the members.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
