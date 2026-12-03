// Deliberate-failure demonstration for issue #38, removed again in the next
// commit. A bundle is one process, so this variable is one variable for every
// file in it; a file on its own starts from zero.

int demoWrites = 0;
