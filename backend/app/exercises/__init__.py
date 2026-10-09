"""Exercise engine: what an exercise looks like to the client, how it is generated and graded.

An exercise is decomposed into stimuli (what the learner sees or hears), a response
widget (how they answer) and a grader. The client only knows stimulus and response
kinds, so a new exercise type built from existing kinds needs no client code.
"""
