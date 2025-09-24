### Homework 2: HTTP Client.

The goal of this assignment is to create a command-line HTTP client that can download files (text and binary) from a specified URL and save them locally. The program is built using sockets and does not rely on any external HTTP or file download libraries.

---

### Files

- `http_client.py`: The main program file.
    

---

### Test Cases

You might want to use the command called `diff` in Linux to check if the files are different.

1. Small text file at https://zechuncao.com/teaching/csci4406/testfiles/test1.txt
2. Small binary file at https://zechuncao.com/teaching/csci4406/testfiles/test2.png
3. Empty file at https://zechuncao.com/teaching/csci4406/testfiles/test3.txt
4. An executable at https://zechuncao.com/teaching/csci4406/testfiles/minigzip
5. An object file at https://zechuncao.com/teaching/csci4406/testfiles/inffast.o
6. Makefile at https://zechuncao.com/teaching/csci4406/testfiles/Makefile
7. PDF file at https://zechuncao.com/teaching/csci4406/testfiles/25F_CSCI4406_900_Computer_Networks_Syllabus.pdf


---

### How to Run

To use the program, launch it from the command line with the `-u` and `-o` flags.

Bash

```
./http_client.py -u <url> -o <output_file>
```

- `<url>`: The full URL of the file to be downloaded.
    
- `<output_file>`: The name of the file where the downloaded content will be saved.
    

**Example:**

Bash

```
./http_client.py -u https://zechuncao.com/teaching/csci4406/testfiles/test1.txt -o test1.txt
```

---

### Implementation

- The program sends a valid **HTTP request** to the server.
    
- It then reads and **parses the HTTP response** from the same socket.
    
- The program prints both the inbound and outbound messages, which is helpful for debugging.
    
- This client uses the basic parts of the **HTTP/1.0 protocol** and is not designed to handle redirects or persistent connections.
    

---

### Questions

1. What is the difference between `http_client` (what you wrote), `curl`, and `wget`? Use those tools and read about them online before you answer this question.

`http_client` is a simplified version of `curl` and `wget`. It builds the HTTP request, opens a socket, wraps TLS, parses headers, and writes the body to a file. The other tools have more advanced features such as use of `libcurl`, and use cases beyond GET requests and TLS.


2. Some websites allow only certain browsers (e.g., Firefox) to download content. When an HTTP request comes in, those servers check what browser is sending the request. How can you write `http_client` so it is able to download that content despite that check?

A potential change could update `build_request` method to pass in the `user_agent` parameter to act as the Firefox agent. Making the agent hold the intended title, potentially tricking the UA checks into accepting the download. Along with that change, the headers may need to be updated to be compatible with the download.

3. If you were running such a website that needed to restrict its content to a certain browser, how can you prevent programs like `http_client` from downloading the content from your site?

To prevent third party programs from downloading content from a site, implementing header fingerprinting and rate limiting could be used to mitigate this. Using header fingerprinting, the sets of headers can be shuffled in a way that is much more difficult to guess and fake through the programs. Rate limiting, or behavior analysis, can be implemented block clients that are unusual or request too much content in a short period.
