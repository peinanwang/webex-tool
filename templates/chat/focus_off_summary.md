{#
  Posted automatically after focus mode turns off: the summary of that session.
  Placeholders:
    summary: the summary text (from summary/summary.md)
    summary_id: its number
    link: opens it in the Webex Focus web page
    downloads: links to download it as a file: downloads.txt, downloads.docx
#}
📋 **Here's what you missed while you were focused:**

{{ summary }}

⬇️ Download: [text file]({{ downloads.txt }}) · [Word]({{ downloads.docx }})
