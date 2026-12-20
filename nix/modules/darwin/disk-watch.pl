use strict;
use warnings;
use File::Path qw(make_path);
use File::Temp qw(tempfile);
use JSON::PP qw(decode_json);
use POSIX qw(strftime);

umask 077;
my $home = $ENV{HOME};
die "HOME unavailable\n" unless defined($home) && $home =~ m{^/} && -d $home;
my $dir = "$home/Library/Application Support/dotfiles/disk-watch";
my $report = "$dir/report.json";
make_path($dir, { mode => 0700 });
die "Invalid report directory\n" unless !-l $dir && -O $dir && ((stat($dir))[2] & 077) == 0;

sub read_command {
    my ($timeout, @command) = @_;
    my $pid = open(my $out, '-|');
    return (undef, 0) unless defined $pid;
    if (!$pid) {
        open(STDERR, '>', '/dev/null') or POSIX::_exit(126);
        exec(@command) or POSIX::_exit(127);
    }
    my ($data, $ok);
    eval {
        local $SIG{ALRM} = sub { die "timeout\n" };
        alarm $timeout;
        $data = do { local $/; <$out> };
        $ok = close($out);
        alarm 0;
    };
    if ($@) {
        alarm 0;
        kill 'KILL', $pid;
        close($out);
        return (undef, 0);
    }
    return ($data, $ok);
}

my ($df, $df_ok) = read_command(12, '/bin/df', '-kP', $home);
die "Disk capacity unavailable\n" unless $df_ok
    && $df =~ /^\S+[ \t]+\d+[ \t]+\d+[ \t]+(\d+)[ \t]+\d+%/m;
my $available = 0 + $1;
my %paths = (
    bazel => '.bazel', bazel_cache => 'Library/Caches/bazel',
    minikube => '.minikube', colima => '.colima',
    omlx_models => '.omlx/models', ollama_models => '.ollama/models',
    downloads => 'Downloads',
);
my %sizes;
for my $key (sort keys %paths) {
    my $path = "$home/$paths{$key}";
    if (-l $path) {
        $sizes{$key} = {state => 'partial'};
    } elsif (!-e $path) {
        $sizes{$key} = {state => $!{ENOENT} ? 'absent' : 'partial'};
    } elsif (!-d $path) {
        $sizes{$key} = {state => 'partial'};
    } else {
        my ($du, $ok) = read_command(12, '/usr/bin/du', '-skx', $path);
        my $size = defined $du && $du =~ /^([0-9]+)\t/ ? 0 + $1 : undef;
        $sizes{$key} = {state => $ok && defined $size ? 'complete' : 'partial'};
        $sizes{$key}{kib} = $size if defined $size;
    }
}
my $record = {
    started_utc => strftime('%Y-%m-%dT%H:%M:%SZ', gmtime($^T)),
    available_kib => $available, directories => \%sizes,
};
my @samples;
if (-e $report || -l $report) {
    die "Invalid report file\n" unless !-l $report && -f $report && -O $report
        && ((stat($report))[2] & 077) == 0 && -s $report < 16384;
    open(my $old, '<', $report) or die "Cannot read report\n";
    my $prior = decode_json(do { local $/; <$old> });
    close($old);
    die "Unsupported report schema\n" unless $prior->{schema} == 1 && ref($prior->{samples}) eq 'ARRAY';
    @samples = ($prior->{samples}[-1]) if @{$prior->{samples}};
}
push @samples, $record;
my ($fh, $tmp) = tempfile('report.XXXXXXXX', DIR => $dir);
print {$fh} JSON::PP->new->canonical->pretty->encode({schema => 1, samples => \@samples})
    or die "Cannot write report\n";
close($fh) or die "Cannot close report\n";
rename($tmp, $report) or die "Cannot publish report\n";
