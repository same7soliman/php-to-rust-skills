# Files and publication

A nightly exporter replaces `catalog.csv` while another process imports it. The example contract allows the reader to see the old file or the complete new file. A mixture of the two is a failure.

## Build a disposable directory

Start with a known two-row export. Generate a replacement with a different row count, a quoted comma, an embedded newline and a non-ASCII name. Capture the exact PHP bytes and a second view parsed by the receiving application. Count logical CSV records with a CSV reader.

## Interrupt the writer

| Stop point | Check from a new reader |
| --- | --- |
| Before the first output byte | The original file is readable. |
| Halfway through a quoted field | The public path still contains the complete original. |
| After closing the new file, before publication | A restart can handle leftover temporary files. |
| After publication, before recording success | The full replacement is readable. A retry publishes the same records once. |

For a local filesystem, one design writes a temporary file in the destination directory, checks write and flush errors, closes it, then replaces the public path using the platform's supported operation. Test replacement on the actual storage type. For an object store, exercise the reader's version or manifest selection explicitly.

## Diagnose differences

When parsed rows agree but bytes differ, compare the encoding marker, newline convention, quoting and final terminator. If a new process can read the file but the importer cannot, check path resolution, file permissions and whether the importer retains an old open handle.

A process interruption tests visibility and restart behavior. Durability across power loss needs a separate storage-specific test.
