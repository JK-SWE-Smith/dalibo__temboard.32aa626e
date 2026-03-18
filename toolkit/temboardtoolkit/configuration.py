# The configuration API merges args, file, environment and defaults safely,
# even when reloading.

import logging
import os
from argparse import SUPPRESS as SUPPRESS_ARG

from .errors import UserError
from .log import LastnameFilter
from .utils import DotDict

logger = logging.getLogger(LastnameFilter.root + ".configuration")


class OptionSpec:
    REQUIRED = object()

    # Hold known name and default of an option.
    #
    # An option *must* be specified to follow the principle of *validated your
    # inputs*.
    #
    # Defining defaults here is agnostic from origin : argparse, environ,
    # ConfigParser, etc. The origin of configuration must not take care of
    # default nor validation.
    #
    # Set default to OptionSpec.REQUIRED to enforce user definition of option
    # value.
    #
    # Option value can be None, meaning it is undefined.

    def __init__(self, section, name, validator=None, default=None):
        self.section = section
        self.name = name
        self.default = default
        self.validator = validator

    def __repr__(self):
        return f"<OptionSpec {self}>"

    def __str__(self):
        return f"{self.section}_{self.name}"

    def __eq__(self, other):
        return str(self) == str(other)

    def __hash__(self):
        return hash(str(self))

    @property
    def required(self):
        return self.default is self.REQUIRED

    def add_argument(self, parser, *a, **kw):
        help_ = kw.get("help")
        if help_:
            help_ = help_ % dict(
                default="*required*" if self.required else self.default
            )
            # Escape % for Argparse formatting.
            kw["help"] = help_.replace("%", "%%")

        kw.setdefault("dest", str(self))
        kw.setdefault("default", SUPPRESS_ARG)

        return parser.add_argument(*a, **kw)

    def validate(self, value):
        if value.value is None or not self.validator:
            return value.value

        try:
            return self.validator(value.value)
        except ValueError as e:
            logger.error("Invalid %s from %s: %s...", value.name, value.origin, e)
            raise


class Value:
    # Hold an option value and its origin
    def __init__(self, name, value, origin):
        self.name = name
        self.value = value
        self.origin = origin

    def __repr__(self):
        return "<%(name)s=%(value)r %(origin)s>" % self.__dict__


def iter_args_values(args):
    # Walk args from argparse and yield values.
    if not args:
        return

    for k, v in args.__dict__.items():
        yield Value(k, v, "args")


def iter_configparser_values(parser, filename="config"):
    for section in parser.sections():
        for name, value in parser.items(section):
            name = f"{section}_{name}"

            if value.startswith('"') and value.startswith('"'):
                raise UserError(
                    "You must not quote string in configuration (%s)."
                    % name.replace("_", ".")
                )

            if value.startswith("'") and value.startswith("'"):
                raise UserError(
                    "You must not quote string in configuration (%s)."
                    % name.replace("_", ".")
                )

            yield Value(name, value, origin=filename)


def iter_environ_values(environ):
    environ = environ or {}
    prefix = "TEMBOARD_"
    for k, v in environ.items():
        if not k.startswith(prefix):
            continue

        k = k.lower()
        if hasattr(v, "decode"):
            v = v.decode("utf-8")

        # Yield the value with temboard prefix so we don't have to define
        # TEMBOARD_TEMBOARD_* to set a value in temboard section.
        yield Value(k, v, "environ")
        yield Value(k[len(prefix) :], v, "environ")


def iter_defaults(specs):
    # Walk specs flat dict and yield default values.
    for spec in specs.values():
        if spec.required:
            continue
        yield Value(str(spec), spec.default, "defaults")


class MergedConfiguration(DotDict):

    def __init__(self, specs=None):
        """Initialize the merged configuration with optional specs."""
        super().__init__()
        self._specs = {}
        if specs:
            self.add_specs(specs)

    def add_specs(self, specs):
        """Add specs to the configuration."""
        self._specs.update(specs)
        # Add defaults for non-required specs
        for spec in specs.values():
            if not spec.required and spec.default is not None:
                key = str(spec)
                if key not in self:
                    self[key] = spec.default

    def remove_specs(self, specs):
        """Remove specs from the configuration."""
        for spec in specs.values():
            key = str(spec)
            if key in self:
                del self[key]
            if key in self._specs:
                del self._specs[key]

    def add_values(self, values):
        """Add values to the configuration."""
        for value in values:
            self[value.name] = value.value

    def check_required(self):
        """Check that all required options are present."""
        for spec in self._specs.values():
            if spec.required and str(spec) not in self:
                raise UserError(
                    "Missing required configuration option: %s"
                    % str(spec).replace("_", ".")
                )

    def load(self, args=None, environ=None, parser=None, pwd=None, reload_=False):
        """Load configuration from all sources.
        
        Merge order: defaults, environ, config file, args.
        Later sources override earlier ones.
        """
        # Clear existing values on reload
        if reload_:
            for key in list(self.keys()):
                del self[key]

        # Add defaults first (lowest priority)
        self.add_values(iter_defaults(self._specs))

        # Add environment variables
        if environ:
            self.add_values(iter_environ_values(environ))

        # Add config file values
        if parser:
            self.add_values(iter_configparser_values(parser))

        # Add command-line args (highest priority)
        if args:
            self.add_values(iter_args_values(args))

        # Check required options
        self.check_required()

        # Validate values using spec validators
        for spec in self._specs.values():
            key = str(spec)
            if key in self:
                value = Value(key, self[key], "config")
                try:
                    validated = spec.validate(value)
                    self[key] = validated
                except ValueError:
                    raise UserError(
                        "Invalid configuration value for %s"
                        % key.replace("_", ".")
                    )

        return self
