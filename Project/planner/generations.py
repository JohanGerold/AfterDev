"""A resource's generation identifies an availability epoch."""
from dataclasses import dataclass
from hashlib import sha256

from .dependencies import RESOURCES


@dataclass(frozen=True)
class ResourceState:
    connected: bool = True
    generation: int = 1

    def __post_init__(self):
        if type(self.connected) is not bool or type(self.generation) is not int or self.generation < 1:
            raise ValueError("Invalid resource state")

    def transition(self, connected):
        if type(connected) is not bool:
            raise ValueError("Resource availability must be boolean")
        return self if connected == self.connected else ResourceState(connected, self.generation + 1)

    @property
    def stateHash(self):
        return sha256(f"afterdev-resource-v1:{int(self.connected)}:{self.generation}".encode("ascii")).hexdigest()

    def document(self):
        return {"connected": self.connected, "generation": self.generation, "stateHash": self.stateHash}


def generation_numbers(states):
    return {resource: state.generation for resource, state in states.items()}


def initial_generations():
    return dict.fromkeys(RESOURCES, ResourceState().generation)
